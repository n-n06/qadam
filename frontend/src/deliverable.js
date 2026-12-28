// The result of a task: a link to a Google Doc, a GitHub pull request, a Figma file. No React here, so `npm test` can
// check it without a browser. The API accepts only http(s) links; the page checks again before it makes a link.

const parse = (url) => {
  try {
    return new URL(url);
  } catch {
    return null;
  }
};

/** True for an http(s) address: anything else (javascript:, data:, a bare word) is never shown as a link. */
export function isLink(url) {
  const u = typeof url === "string" ? parse(url.trim()) : null;
  return Boolean(u && (u.protocol === "https:" || u.protocol === "http:") && u.hostname);
}

const GOOGLE = { document: "Google Docs", spreadsheets: "Google Sheets", presentation: "Google Slides", forms: "Google Forms" };

/** A short name for the link: «PR #6», «Коммит ae6fc4f», «Google Docs», or the site. null when it is not a link. */
export function deliverableLabel(url) {
  if (!isLink(url)) return null;
  const u = parse(url.trim());
  const host = u.hostname.replace(/^www\./, "");
  if (host === "github.com") {
    const pr = u.pathname.match(/^\/[^/]+\/[^/]+\/pull\/(\d+)/);
    if (pr) return `PR #${pr[1]}`;
    const commit = u.pathname.match(/^\/[^/]+\/[^/]+\/commit\/([0-9a-f]{7,40})/i);
    if (commit) return `Коммит ${commit[1].slice(0, 7)}`;
  }
  if (host === "docs.google.com") return GOOGLE[u.pathname.split("/")[1]] ?? "Google Docs";
  if (host === "drive.google.com") return "Google Drive";
  if (host === "figma.com" || host.endsWith(".figma.com")) return "Figma";
  if (host === "miro.com" || host.endsWith(".miro.com")) return "Miro";
  return host;
}
