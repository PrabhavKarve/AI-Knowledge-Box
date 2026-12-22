require('esbuild').buildSync({
  entryPoints: ['main.jsx'],
  bundle: true,
  minify: true,
  outdir: 'dist'
})
