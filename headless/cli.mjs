#!/usr/bin/env node
import {parseArgs} from 'node:util';
import {createWorkspace,tools} from './workspace.mjs';
const usage='shallowgroove [--workspace DIR] <tools | mcp | TOOL> [JSON arguments]\nUse tools to list commands and schemas. Paths are relative to the workspace. Output files must be new.';
async function main(){
 const {values,positionals:[command,input,...extra]}=parseArgs({allowPositionals:true,options:{workspace:{type:'string'},help:{type:'boolean',short:'h'}}});
 if(values.help||!command){console.log(usage);return;}
 if(extra.length)throw Error(usage);
 if(command==='tools'){console.log(JSON.stringify(tools,null,2));return;}
 if(command==='mcp'&&!values.workspace)throw Error('Specify --workspace DIR for the MCP server');
 const call=await createWorkspace(values.workspace??process.cwd());
 if(command==='mcp'){if(input)throw Error(usage);const {serveMcp}=await import('./mcp.mjs');await serveMcp(tools,call);return;}
 console.log(JSON.stringify(await call(command,JSON.parse(input??'{}')),null,2));
}
main().catch(error=>{console.error(error.message);process.exitCode=1;});
