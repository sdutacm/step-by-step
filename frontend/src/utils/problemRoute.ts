export function problemPath(sourceLabel: string, remoteProblemKey: string): string {
  const cleanKey = remoteProblemKey.replace(/^practice:/, '')
  return `/problems/${encodeURIComponent(sourceLabel)}/${encodeURIComponent(cleanKey)}`
}
