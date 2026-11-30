import {McpServer,fromJsonSchema} from '@modelcontextprotocol/server';
import {serveStdio} from '@modelcontextprotocol/server/stdio';
import {appVersion} from '../src/model/project-version.mjs';

/** Expose the same commands and input validation as the local CLI over MCP stdio. */
function projectServer(tools,call){
 const server=new McpServer({name:'shallowgroove',version:appVersion});
 let tail=Promise.resolve();
 for(const {name,description,inputSchema} of tools){
  server.registerTool(name,{description,inputSchema:fromJsonSchema(inputSchema)},async args=>{
   // A client can pipeline requests; a following inspection must see a preceding edit.
   const result=tail.then(()=>call(name,args));
   tail=result.catch(()=>{});
   try{
    const value=await result;
    return {content:[{type:'text',text:JSON.stringify(value)}]};
   }catch(error){
    return {isError:true,content:[{type:'text',text:error instanceof Error?error.message:String(error)}]};
   }
  });
 }
 return server;
}

export function serveMcp(tools,call){
 return serveStdio(()=>projectServer(tools,call));
}
