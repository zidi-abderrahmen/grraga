export function repoDisplayName(repoUrl: string): string {
  const match = repoUrl.match(/github\.com\/([^/\s?#]+)\/([^/\s?#]+)/i);
  if (match) return `${match[1]}/${match[2].replace(/\.git$/i, "")}`;
  return repoUrl.trim();
}
