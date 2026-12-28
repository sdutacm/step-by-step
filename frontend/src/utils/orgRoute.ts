export const PERSONAL_ORG_SLUG = 'personal'

export function orgPath(orgSlug: string | null | undefined, subPath = 'plans'): string {
  const slug = orgSlug?.trim() || PERSONAL_ORG_SLUG
  const cleanSub = subPath.replace(/^\/+/, '')
  return cleanSub
    ? `/org/${encodeURIComponent(slug)}/${cleanSub}`
    : `/org/${encodeURIComponent(slug)}`
}

export function defaultOrgHomePath(orgSlug: string | null | undefined): string {
  const slug = orgSlug?.trim() || PERSONAL_ORG_SLUG
  return orgPath(slug, slug === PERSONAL_ORG_SLUG ? 'lists' : 'plans')
}
