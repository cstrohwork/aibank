import {build} from 'esbuild';
import {mkdir,rm,copyFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const dir=fileURLToPath(new URL('.',import.meta.url));
const dist=new URL('./dist/',import.meta.url);
await rm(dist,{recursive:true,force:true});await mkdir(dist);
await build({absWorkingDir:dir,entryPoints:['portal.js'],bundle:true,minify:true,outfile:'dist/portal.js'});
for(const name of ['index.html','portal.css'])await copyFile(new URL(name,import.meta.url),new URL(name,dist));
// Do not bundle or copy provider configuration, example placeholders, credentials,
// private research datasets or source maps. Operator supplies reviewed public config separately.
