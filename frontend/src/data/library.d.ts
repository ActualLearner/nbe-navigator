// The virtual modules of vite.library.js.
type PageParts = ReturnType<typeof import('./pageParts.js').pageParts>

declare module 'library:landing' {
  const part: PageParts['landing']
  export default part
}
declare module 'library:library' {
  const part: PageParts['library']
  export default part
}
declare module 'library:newest' {
  const part: PageParts['newest']
  export default part
}
declare module 'library:topics' {
  const part: PageParts['topics']
  export default part
}
declare module 'library:documents' {
  const part: PageParts['documents']
  export default part
}
