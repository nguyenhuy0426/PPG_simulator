-- Placeholders are highlighted, references get a hanging indent, table notes are small (PDF build only;
-- the Word build uses the styles of the same names in reference.docx).
function Span(el)
  if el.attributes["custom-style"] == "Placeholder" and FORMAT:match("latex") then
    local out = {pandoc.RawInline("latex", "\\hl{")}
    for _, x in ipairs(el.content) do out[#out+1] = x end
    out[#out+1] = pandoc.RawInline("latex", "}")
    return out
  end
end
function Div(el)
  if not FORMAT:match("latex") then return nil end
  local style = el.attributes["custom-style"]
  if style == "Reference" then
    local out = {pandoc.RawBlock("latex", "\\begingroup\\raggedright\\setlength{\\parindent}{0pt}\\everypar{\\hangindent=1.5em\\hangafter=1}\\setlength{\\parskip}{2pt}\\setstretch{1.15}\\small")}
    for _, b in ipairs(el.content) do out[#out+1] = b end
    out[#out+1] = pandoc.RawBlock("latex", "\\par\\endgroup")
    return out
  elseif style == "TableNote" then
    local out = {pandoc.RawBlock("latex", "\\begingroup\\footnotesize\\setstretch{1.0}\\vspace{-0.6em}")}
    for _, b in ipairs(el.content) do out[#out+1] = b end
    out[#out+1] = pandoc.RawBlock("latex", "\\par\\endgroup")
    return out
  end
end
