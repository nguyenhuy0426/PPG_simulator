// max30102_flicker.cpp — native on/off writer of the MAX30102 mode: one or more DACs on one schedule.
//
// Same protocol as hw/max30102_flicker.py (read that file first): same arguments, same stdin/stdout protocol, same
// schedule (sleep to SPIN_S before each deadline, spin the rest, restart the schedule after STALL_PERIODS missed
// periods), same I2C transaction (SMBus "write byte data" = the MCP4725 fast-mode write [0 0 PD1 PD0 D11..D8]
// [D7..D0]), same exit (every DAC parked at 0, one line "writes <n> errors <n> seconds <s>", n summed over the DACs).
//
//   max30102_flicker <i2c bus> <DAC address>[,<DAC address>...] <toggles per second> <peak code>
//
// Several addresses share one schedule: each toggle writes them back to back in the order given. One bus carries
// one transaction at a time, so a second writer (thread or process) on another schedule only waits for the bus and
// shifts its write times; two processes, one per LED, made both MAX30102 receivers lose the pulse (bench,
// 4 Dec 2026), while each LED alone was read.
//
// Threads: a reader thread drains stdin and keeps only the newest row of levels in one atomic slot (12 bits per DAC
// packed in a 64-bit word), so the input never queues up behind the timing loop and the app's pipe never fills.
// The timing thread (main) only loads that slot: no lock, no allocation, no syscall but the I2C writes.
//
// stdin: one line per update holding one decimal DAC code per address; "q" or end of stdin stops. A malformed line
// stops the writer with exit status 1. SIGTERM / SIGINT stop it like "q".
// Build: make -C hw/native (g++ -O2 -pthread). -DFLICKER_FAKE_I2C writes to a log file instead of the bus (tests
// only). -DFLICKER_TIMING also writes every toggle's CLOCK_MONOTONIC time (float64, s) to $MAX30102_FLICKER_TIMING.
#include <fcntl.h>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include <array>
#include <atomic>
#include <cerrno>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <memory>
#include <string>
#include <thread>
#include <vector>

namespace {

constexpr double SPIN_S = 0.0002;    // spin the last 200 us before a deadline: sleep alone overshoots
constexpr int STALL_PERIODS = 4;     // behind by more than this: start the schedule again instead of a burst
constexpr size_t MAX_DACS = 4;       // 4 x 12 bits fit the 64-bit level slot with the flag bits
constexpr size_t MAX_PENDING = 65536;
constexpr int POLL_MS = 50;          // the reader re-checks the stop flag this often

volatile std::sig_atomic_t g_signal = 0;
std::atomic<bool> g_stop{false};
std::atomic<int> g_status{0};        // 1: malformed input
std::atomic<uint64_t> g_levels{0};   // newest levels, 12 bits per DAC

void on_signal(int) { g_signal = 1; }

bool stopping() { return g_signal != 0 || g_stop.load(std::memory_order_relaxed); }

double now_s() {
    timespec ts{};
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return static_cast<double>(ts.tv_sec) + static_cast<double>(ts.tv_nsec) * 1e-9;
}

void sleep_until(double t) {
    timespec ts{};
    ts.tv_sec = static_cast<time_t>(t);
    ts.tv_nsec = static_cast<long>((t - static_cast<double>(ts.tv_sec)) * 1e9);
    if (ts.tv_nsec >= 1000000000L) {
        ts.tv_sec += 1;
        ts.tv_nsec -= 1000000000L;
    }
    // EINTR (a signal): return early; the caller spins to the deadline and the loop then sees the stop.
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, nullptr);
}

// base 10 as Python's int(text); base 0 (0x.. hex) as int(text, 0) for addresses.
bool parse_long(const std::string& text, long& out, int base = 10) {
    errno = 0;
    char* end = nullptr;
    out = std::strtol(text.c_str(), &end, base);
    return !text.empty() && errno == 0 && end != text.c_str() && *end == '\0';
}

std::vector<std::string> split(const std::string& text, const char* separators) {
    std::vector<std::string> parts;
    size_t pos = text.find_first_not_of(separators);
    while (pos != std::string::npos) {
        const size_t end = text.find_first_of(separators, pos);
        parts.push_back(text.substr(pos, end == std::string::npos ? std::string::npos : end - pos));
        pos = end == std::string::npos ? end : text.find_first_not_of(separators, end);
    }
    return parts;
}

uint64_t pack(const std::vector<long>& codes, long peak) {
    uint64_t word = 0;
    for (size_t i = 0; i < codes.size(); ++i) {
        const long v = codes[i] < 0 ? 0 : (codes[i] > peak ? peak : codes[i]);
        word |= static_cast<uint64_t>(v) << (12 * i);
    }
    return word;
}

long unpack(uint64_t word, size_t i) { return static_cast<long>((word >> (12 * i)) & 0xFFF); }

// Reader thread: newest complete line wins; older lines are dropped, never queued.
void read_levels(size_t width, long peak) {
    std::string pending;
    std::array<char, 4096> chunk{};
    pollfd pfd{STDIN_FILENO, POLLIN, 0};
    while (!stopping()) {
        const int ready = poll(&pfd, 1, POLL_MS);
        if (ready < 0 && errno != EINTR) {
            break;
        }
        if (ready <= 0) {
            continue;
        }
        const ssize_t n = ::read(STDIN_FILENO, chunk.data(), chunk.size());
        if (n < 0) {
            if (errno == EINTR || errno == EAGAIN) {
                continue;
            }
            break;
        }
        if (n == 0) {
            break;                                         // the app closed the pipe
        }
        pending.append(chunk.data(), static_cast<size_t>(n));
        size_t start = 0;
        for (size_t nl; (nl = pending.find('\n', start)) != std::string::npos; start = nl + 1) {
            const std::vector<std::string> tokens = split(pending.substr(start, nl - start), " \t\r\f\v");
            if (tokens.empty()) {
                continue;
            }
            if (tokens.size() == 1 && tokens[0] == "q") {
                g_stop = true;
                return;
            }
            std::vector<long> codes;
            for (const std::string& token : tokens) {
                long value = 0;
                if (!parse_long(token, value)) {
                    break;
                }
                codes.push_back(value);
            }
            if (codes.size() != tokens.size() || codes.size() != width) {
                g_status = 1;
                g_stop = true;
                return;
            }
            g_levels.store(pack(codes, peak), std::memory_order_relaxed);
        }
        pending.erase(0, start);
        if (pending.size() > MAX_PENDING) {                // no newline in 64 KiB: not the app's protocol
            g_status = 1;
            break;
        }
    }
    g_stop = true;
}

#ifdef FLICKER_FAKE_I2C
// Test build (tests/test_max30102_mode.py): every write appended as "<address> <code>" to $MAX30102_FLICKER_FAKE_LOG,
// the format of the tests' fake smbus2 for the Python writer. Never started by the app.
class Dac {
public:
    Dac(int /*bus*/, int address) : address_(address) {
        const char* path = std::getenv("MAX30102_FLICKER_FAKE_LOG");
        file_ = path ? std::fopen(path, "a") : nullptr;
    }
    ~Dac() {
        if (file_) {
            std::fclose(file_);
        }
    }
    Dac(const Dac&) = delete;
    Dac& operator=(const Dac&) = delete;

    bool ok() const { return file_ != nullptr; }

    bool write(long code) const {
        return std::fprintf(file_, "%d %ld\n", address_, (((code >> 8) & 0x0F) << 8) | (code & 0xFF)) > 0 &&
               std::fflush(file_) == 0;
    }

private:
    int address_;
    std::FILE* file_ = nullptr;
};
#else
class Dac {
public:
    Dac(int bus, int address) {
        const std::string path = "/dev/i2c-" + std::to_string(bus);
        fd_ = ::open(path.c_str(), O_RDWR | O_CLOEXEC);
        if (fd_ >= 0 && ioctl(fd_, I2C_SLAVE, address) < 0) {
            ::close(fd_);
            fd_ = -1;
        }
    }
    ~Dac() {
        if (fd_ >= 0) {
            ::close(fd_);
        }
    }
    Dac(const Dac&) = delete;
    Dac& operator=(const Dac&) = delete;

    bool ok() const { return fd_ >= 0; }

    // SMBus write byte data, as smbus2.SMBus.write_byte_data(address, (code >> 8) & 0x0F, code & 0xFF).
    bool write(long code) const {
        i2c_smbus_data data{};
        data.byte = static_cast<__u8>(code & 0xFF);
        i2c_smbus_ioctl_data args{};
        args.read_write = I2C_SMBUS_WRITE;
        args.command = static_cast<__u8>((code >> 8) & 0x0F);
        args.size = I2C_SMBUS_BYTE_DATA;
        args.data = &data;
        return ioctl(fd_, I2C_SMBUS, &args) >= 0;
    }

private:
    int fd_ = -1;
};
#endif  // FLICKER_FAKE_I2C

bool parse_addresses(const std::string& text, std::vector<int>& out) {
    const std::vector<std::string> parts = split(text, ",");
    if (parts.empty() || parts.size() > MAX_DACS) {
        return false;
    }
    for (const std::string& part : parts) {
        long address = 0;
        if (!parse_long(part, address, 0) || address < 0x03 || address > 0x77) {
            return false;
        }
        out.push_back(static_cast<int>(address));
    }
    return true;
}

}  // namespace

int main(int argc, char** argv) {
    long bus = 0, peak = 0;
    std::vector<int> addresses;
    char* end = nullptr;
    const double rate_hz = argc == 5 ? std::strtod(argv[3], &end) : 0.0;
    if (argc != 5 || !parse_long(argv[1], bus) || !parse_addresses(argv[2], addresses) || end == argv[3] ||
        *end != '\0' || !parse_long(argv[4], peak) || rate_hz <= 0.0 || peak < 0 || peak > 4095) {
        std::fprintf(stderr,
                     "usage: %s <i2c bus> <DAC address>[,<DAC address>...] <writes per second> <peak code 0-4095>\n",
                     argv[0]);
        return 2;
    }
    struct sigaction sa {};
    sa.sa_handler = on_signal;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGTERM, &sa, nullptr);
    sigaction(SIGINT, &sa, nullptr);
    std::signal(SIGPIPE, SIG_IGN);

    const double started = now_s();
    std::vector<std::unique_ptr<Dac>> dacs;
    for (const int address : addresses) {
        dacs.push_back(std::make_unique<Dac>(static_cast<int>(bus), address));
        if (!dacs.back()->ok()) {
            std::fprintf(stderr, "max30102_flicker: cannot open /dev/i2c-%ld address 0x%02x: %s\n", bus, address,
                         std::strerror(errno));
            return 1;
        }
    }
    const size_t n = dacs.size();
    long errors = 0;
    auto write_all = [&](uint64_t word) {
        for (size_t i = 0; i < n; ++i) {
            if (!dacs[i]->write(unpack(word, i))) {
                ++errors;
            }
        }
    };
#ifdef FLICKER_TIMING
    std::vector<double> stamps;
    stamps.reserve(1 << 20);
#endif

    std::thread reader(read_levels, n, peak);
    const double period = 1.0 / rate_hz;
    long toggles = 0;
    bool on = false;
    double deadline = now_s();
    while (!stopping()) {
        if (deadline - now_s() > SPIN_S) {
            sleep_until(deadline - SPIN_S);
        }
        while (now_s() < deadline) {
        }
        deadline += period;
        if (now_s() - deadline > STALL_PERIODS * period) {
            deadline = now_s() + period;
        }
        on = !on;
        write_all(on ? g_levels.load(std::memory_order_relaxed) : 0);
#ifdef FLICKER_TIMING
        stamps.push_back(now_s());
#endif
        ++toggles;
    }
    g_stop = true;
    reader.join();
    write_all(0);
    std::printf("writes %ld errors %ld seconds %.1f\n", toggles * static_cast<long>(n), errors, now_s() - started);
    std::fflush(stdout);
#ifdef FLICKER_TIMING
    if (const char* path = std::getenv("MAX30102_FLICKER_TIMING")) {
        if (FILE* f = std::fopen(path, "wb")) {
            std::fwrite(stamps.data(), sizeof(double), stamps.size(), f);
            std::fclose(f);
        }
    }
#endif
    return g_status.load();
}
