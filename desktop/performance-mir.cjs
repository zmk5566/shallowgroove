const {spawn} = require('node:child_process');
const {existsSync} = require('node:fs');
const {join} = require('node:path');
const {createInterface} = require('node:readline');

function pythonPath(directory) {
 if (process.env.SHALLOWGROOVE_MIR_PYTHON) return process.env.SHALLOWGROOVE_MIR_PYTHON;
 const windows = process.platform === 'win32';
 const venv = windows ? ['Scripts','python.exe'] : ['bin','python'];
 const managed = directory && join(directory,'mir-venv',...venv);
 if (managed && existsSync(managed)) return managed;
 if (process.env.VIRTUAL_ENV) return join(process.env.VIRTUAL_ENV,...venv);
 if (process.env.CONDA_PREFIX) return join(process.env.CONDA_PREFIX,...(windows ? ['python.exe'] : venv));
 return windows ? 'python' : 'python3';
}

function createPerformanceMir({directory, python = pythonPath(directory), args = ['-u',join(__dirname,'performance-mir.py')], timeout = 30000} = {}) {
 let child, busy = false, timer, latest, lastPosition, mirError;
 let observedPosition, observedRate;
 function clearValues() {
  latest = lastPosition = mirError = observedPosition = observedRate = undefined;
 }
 function stop() {
  const previous = child;
  child = undefined;
  clearTimeout(timer);
  busy = false;
  clearValues();
  previous?.kill('SIGKILL');
 }
 function reset() {
  if (busy) stop();
  else clearValues();
 }
 function start() {
  const env={...process.env};
  if (directory && !env.NUMBA_CACHE_DIR) env.NUMBA_CACHE_DIR=join(directory,'mir-cache');
  const proc = spawn(python,args,{env,windowsHide:true,stdio:['pipe','pipe','pipe']});
  child = proc;
  let diagnostic = '';
  const fail = reason => {
   if (child !== proc) return;
   stop();
   mirError = reason;
  };
  proc.once('error',error=>fail(error.message));
  proc.stdin.on('error',error=>fail(error.message));
  proc.stderr.setEncoding('utf8').on('data',chunk=>{diagnostic=(diagnostic+chunk).slice(-1024);});
  proc.once('close',code=>fail(diagnostic.trim().split('\n').pop() || 'MIR worker exited ('+code+')'));
  createInterface({input:proc.stdout}).on('line',line=>{
   if (child !== proc) return;
   let value;
   try { value=JSON.parse(line); } catch { return fail('Invalid MIR worker response'); }
   if (!Number.isFinite(value?.centroidHz) || value.centroidHz < 0 || value.centroidPosition !== lastPosition)
    return fail('Invalid MIR worker result');
   latest={centroidHz:value.centroidHz,centroidPosition:value.centroidPosition};
   busy=false;
   clearTimeout(timer);
  });
  return proc;
 }
 function read(message) {
  const {pcm,...result} = message;
  if (result.position < observedPosition || (Number.isFinite(result.sampleRate) && observedRate !== undefined && result.sampleRate !== observedRate)) reset();
  observedPosition=result.position;
  if (Number.isFinite(result.sampleRate)) observedRate=result.sampleRate;
  if (typeof pcm === 'string' && pcm.length && !busy && !mirError && lastPosition !== result.position) {
   try {
    const proc=child || start();
    busy=true;
    lastPosition=result.position;
    proc.stdin.write(JSON.stringify({pcm,sampleRate:result.sampleRate,position:result.position})+'\n');
    timer=setTimeout(()=>{stop();mirError='MIR worker timed out';},timeout);
   } catch(error) {
    stop();
    mirError=error.message;
   }
  }
  return {...result,...latest,...(mirError ? {mirError} : {})};
 }
 return {read,stop,reset};
}
module.exports={createPerformanceMir};
