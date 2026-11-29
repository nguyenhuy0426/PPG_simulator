// max30102_flicker.cpp — native RED on/off writer of the MAX30102 mode.
//
// Same program as hw/max30102_flicker.py (read that file first): same arguments, same stdin/stdout protocol, same
// schedule (sleep to SPIN_S before each deadline, spin the rest, restart the schedule after STALL_PERIODS missed
// periods), same I2C transaction (SMBus "write byte data" = the MCP4725 fast-mode write [0 0 PD1 PD0 D11..D8]
// [D7..D0]), same exit (RED parked at 0, one line "writes <n> errors <n> seconds <s>"). Only the interpreter leaves
// the timing loop: on the Pi 4 the Python writer took ~42 % of a core at 1500 writes/s and its write times carry the
// interpreter's per-iteration cost (docs/hardware-validation/2026-11-29-pi4-perf).
//
//   max30102_flicker <i2c bus> <red DAC address> <writes per second> <peak code>
//
// stdin: on-levels as decimal DAC codes, one per line; "q" or end of stdin stops. A malformed line stops the writer
// with exit status 1 (the Python writer raises ValueError there). SIGTERM / SIGINT stop it like "q".
// Build: make -C hw/native (g++ -O2). Built with -DFLICKER_FAKE_I2C it writes to a log file instead of the bus
// (tests only). Built with -DFLICKER_TIMING it also writes every write's CLOCK_MONOTONIC time
// (float64, seconds) to the file named by $MAX30102_FLICKER_TIMING at exit: bench builds only.
#include <fcntl.h>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include <array>
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>
#include <vector>

namespace {

constexpr double SPIN_S = 0.0002;   // spin the last 200 us before a deadline: sleep alone overshoots
constexpr int STALL_PERIODS = 4;    // behind by more than this: start the schedule again instead of a burst

volatile std::sig_atomic_t g_stop = 0;

void on_signal(int) { g_stop = 1; }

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
    // EINTR (a signal): return early; the caller spins to the deadline and the loop then sees g_stop.
    clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, nullptr);
}

// base 10 as Python's int(text); base 0 (0x.. hex) as int(text, 0) for the address argument.
bool parse_long(const char* text, long& out, int base = 10) {
    errno = 0;
    char* end = nullptr;
    out = std::strtol(text, &end, base);
    return errno == 0 && end != text && *end == '\0';
}

// Non-blocking reader of the level lines. Mirrors _stdin_levels() in the Python writer.
class LevelReader {
public:
    enum class Status { kOk, kStop, kBadLine };

    LevelReader() { fcntl(STDIN_FILENO, F_SETFL, fcntl(STDIN_FILENO, F_GETFL) | O_NONBLOCK); }

    // Appends new levels to `levels`. kStop on end of stdin or "q".
    Status read(std::vector<long>& levels) {
        std::array<char, 4096> chunk{};
        const ssize_t n = ::read(STDIN_FILENO, chunk.data(), chunk.size());
        if (n < 0) {
            return (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) ? Status::kOk : Status::kStop;
        }
        if (n == 0) {
            return Status::kStop;
        }
        pending_.append(chunk.data(), static_cast<size_t>(n));
        size_t start = 0;
        for (size_t nl; (nl = pending_.find('\n', start)) != std::string::npos; start = nl + 1) {
            std::string line = pending_.substr(start, nl - start);
            const size_t a = line.find_first_not_of(" \t\r\f\v");
            if (a == std::string::npos) {
                continue;                          // blank line
            }
            line = line.substr(a, line.find_last_not_of(" \t\r\f\v") - a + 1);
            if (line == "q") {
                return Status::kStop;
            }
            long value = 0;
            if (!parse_long(line.c_str(), value)) {
                return Status::kBadLine;
            }
            levels.push_back(value);
        }
        pending_.erase(0, start);
        if (pending_.size() > 65536) {
            return Status::kBadLine;               // no newline in 64 KiB: not the app's protocol
        }
        return Status::kOk;
    }

private:
    std::string pending_;
};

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

}  // namespace

int main(int argc, char** argv) {
    long bus = 0, address = 0, peak = 0;
    char* end = nullptr;
    const double rate_hz = argc == 5 ? std::strtod(argv[3], &end) : 0.0;
    if (argc != 5 || !parse_long(argv[1], bus) || !parse_long(argv[2], address, 0) || end == argv[3] || *end != '\0' ||
        !parse_long(argv[4], peak) || rate_hz <= 0.0 || address < 0x03 || address > 0x77 || peak < 0 ||
        peak > 4095) {
        std::fprintf(stderr, "usage: %s <i2c bus> <red DAC address> <writes per second> <peak code 0-4095>\n",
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
    const Dac dac(static_cast<int>(bus), static_cast<int>(address));
    if (!dac.ok()) {
        std::fprintf(stderr, "max30102_flicker: cannot open /dev/i2c-%ld address 0x%02lx: %s\n", bus, address,
                     std::strerror(errno));
        return 1;
    }
    long errors = 0;
    auto write = [&](long code) {
        if (!dac.write(code)) {
            ++errors;
        }
    };
#ifdef FLICKER_TIMING
    std::vector<double> stamps;
    stamps.reserve(1 << 20);
#endif

    const double period = 1.0 / rate_hz;
    long level = 0, writes = 0;
    bool on = false;
    int status = 0;
    double deadline = now_s();
    LevelReader reader;
    std::vector<long> levels;
    while (!g_stop) {
        levels.clear();
        const LevelReader::Status got = reader.read(levels);
        if (got == LevelReader::Status::kStop) {
            break;
        }
        if (got == LevelReader::Status::kBadLine) {
            std::fprintf(stderr, "max30102_flicker: malformed level line\n");
            status = 1;
            break;
        }
        if (!levels.empty()) {
            const long v = levels.back();
            level = v < 0 ? 0 : (v > peak ? peak : v);
        }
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
        write(on ? level : 0);
#ifdef FLICKER_TIMING
        stamps.push_back(now_s());
#endif
        ++writes;
    }
    write(0);
    std::printf("writes %ld errors %ld seconds %.1f\n", writes, errors, now_s() - started);
    std::fflush(stdout);
#ifdef FLICKER_TIMING
    if (const char* path = std::getenv("MAX30102_FLICKER_TIMING")) {
        if (FILE* f = std::fopen(path, "wb")) {
            std::fwrite(stamps.data(), sizeof(double), stamps.size(), f);
            std::fclose(f);
        }
    }
#endif
    return status;
}
