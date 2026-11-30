import assert from 'node:assert/strict';
import {test} from 'node:test';
import {Client} from '@modelcontextprotocol/client';
import {StdioClientTransport} from '@modelcontextprotocol/client/stdio';

// An independent SDK client exercises the actual child-process wire protocol.
test('MCP discovers tools, validates inputs and reports recoverable command errors',async()=>{
 const moduleUrl=new URL('../headless/mcp.mjs',import.meta.url).href;
 const handler=`import {serveMcp} from ${JSON.stringify(moduleUrl)};
 let calls=0;
 await serveMcp([{name:'edit',description:'Test edit',inputSchema:{type:'object',properties:{tick:{type:'integer'}},required:['tick']}}],async(name,args)=>{
  if(args.tick<0)throw Error('Invalid tick');return {name,tick:args.tick,calls:++calls};
 });`;
 const client=new Client({name:'studio-test',version:'1.0'});
 try{
  await client.connect(new StdioClientTransport({command:process.execPath,args:['--input-type=module','--eval',handler]}));
  assert.deepEqual((await client.listTools()).tools.map(tool=>tool.name),['edit']);
  assert.equal((await client.callTool({name:'edit',arguments:{tick:'x'}})).isError,true);
  assert.equal((await client.callTool({name:'edit',arguments:{tick:-1}})).isError,true);
  const result=await client.callTool({name:'edit',arguments:{tick:4}});
  assert.deepEqual(result.content,[{type:'text',text:JSON.stringify({name:'edit',tick:4,calls:1})}]);
 }finally{await client.close();}
});
