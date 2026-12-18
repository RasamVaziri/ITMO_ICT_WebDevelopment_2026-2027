import { build } from 'vite'
import { writeFile } from 'node:fs/promises'

// Build the same Vue screens for file:// without a CDN or a second copy of the source.
const { output } = await build({
  build: {write:false, cssCodeSplit:false, rollupOptions:{output:{inlineDynamicImports:true}}}
})
const js = output.find(item => item.type === 'chunk' && item.isEntry).code
const css = output.find(item => item.fileName.endsWith('.css')).source
const html = [
  '<!doctype html><html lang="ru"><meta charset="UTF-8">',
  '<meta name="viewport" content="width=device-width, initial-scale=1">',
  '<title>Пресса СПб · Распределение газет</title><style>',css,'</style>',
  '<body><div id="app"></div><script type="module">',js.replace(/<\/script/gi, '<\\/script'),
  '</script></body></html>'
].join('\n')
await writeFile('standalone.html', html)
