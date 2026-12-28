/**
 * Normalize raw OJ compiler/language strings for display only.
 * Database values remain untouched.
 */
export function normalizeLanguage(raw: string | null | undefined): string {
  if (!raw || !raw.trim()) return '—'
  const text = raw.trim()
  const lower = text.toLowerCase()

  // C++ must be checked before C / GCC (e.g. "C++17 (GCC 7-32)", "GNU G++20", "Clang++")
  if (
    lower.includes('c++') ||
    lower.includes('g++') ||
    lower.includes('cpp') ||
    lower.includes('clang++')
  ) {
    return 'C++'
  }

  // C# before C
  if (lower.includes('c#') || lower.includes('csharp') || lower.includes('mono c#')) {
    return 'C#'
  }

  // JavaScript / TypeScript before Java
  if (lower.includes('typescript')) return 'TypeScript'
  if (lower.includes('javascript') || lower.includes('node.js') || lower.includes('nodejs')) {
    return 'JavaScript'
  }

  // Python / PyPy
  if (lower.includes('python') || lower.includes('pypy')) return 'Python'

  // Java
  if (lower.includes('java')) return 'Java'

  // Rust, Kotlin, Go, Pascal, etc.
  if (lower.includes('rust')) return 'Rust'
  if (lower.includes('kotlin')) return 'Kotlin'
  if (lower === 'go' || lower.startsWith('go ') || lower.startsWith('go1') || lower.includes('golang')) {
    return 'Go'
  }
  if (lower.includes('pascal') || lower.includes('fpc') || lower.includes('delphi')) {
    return 'Pascal'
  }
  if (lower.includes('php')) return 'PHP'
  if (lower.includes('ruby')) return 'Ruby'
  if (lower.includes('swift')) return 'Swift'
  if (lower.includes('scala')) return 'Scala'
  if (lower.includes('haskell') || lower.includes('ghc')) return 'Haskell'

  // C (GCC, GNU C11, Clang, C99, ANSI C, etc.)
  if (
    lower === 'c' ||
    lower.includes('gcc') ||
    lower.includes('clang') ||
    /^gnu\s*c\b/.test(lower) ||
    /^c\d{2}\b/.test(lower) ||
    /\bansi\s*c\b/.test(lower)
  ) {
    return 'C'
  }

  return text
}
