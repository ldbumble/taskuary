import { format } from "sql-formatter";
import beautifier from "js-beautify/js/lib/beautify.js";

const dialects = { mssql: "transactsql", sqlserver: "transactsql", postgres: "postgresql", postgresql: "postgresql", mysql: "mysql", sqlite: "sqlite", sql: "sql" };

// Display only. Never round-trip the preview through the editor, clipboard or approval payload.
export function prettyCode(source, language = "") {
  const raw = String(source ?? "");
  if (!raw.trim() || raw.length > 100000) return raw;
  const lang = String(language).toLowerCase();
  try {
    let result;
    if (Object.hasOwn(dialects, lang)) {
      result = format(raw, { language: dialects[lang], tabWidth: 4, linesBetweenQueries: 0, expressionWidth: 72 });
      // T-SQL session options are single statements, unlike UPDATE assignments.
      if (dialects[lang] === "transactsql") {
        result = result.replace(/^([ \t]*SET)\n[ \t]*((?:NOCOUNT|XACT_ABORT|ANSI_NULLS|QUOTED_IDENTIFIER) (?:ON|OFF)\b)/gim, "$1 $2")
          .replace(/(\bAS)\n[ \t]*([a-z_]\w*\b)/gi, "$1 $2");
      }
      // Never rewrite quoted data or comments, including whitespace in either.
      const protectedParts = /'(?:''|[^'])*'|"(?:""|[^"])*"|\[(?:\]\]|[^\]])*\]|--[^\r\n]*|\/\*[\s\S]*?\*\//g;
      if (JSON.stringify(raw.match(protectedParts)) !== JSON.stringify(result.match(protectedParts))) return raw;
    } else if (["js", "javascript", "json", "typescript", "ts"].includes(lang) || /^\s*(?:function\s+\w+\s*\(|(?:const|let|var)\s+\w+\s*=)/.test(raw)) {
      result = beautifier.js_beautify(raw, { indent_size: 2, wrap_line_length: 88, end_with_newline: false });
    } else if (/^\s*[\[{]/.test(raw)) {
      JSON.parse(raw);
      result = beautifier.js_beautify(raw, { indent_size: 2, wrap_line_length: 88 });
    }
    return result && raw.replace(/\s/g, "") === result.replace(/\s/g, "") ? result : raw;
  } catch {
    return raw;
  }
}
