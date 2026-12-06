import {spawn} from 'node:child_process';
import fs from 'node:fs';
const [,,mode,...args]=process.argv;
const port=9333;
const chrome=spawn('google-chrome',['--headless=new','--no-sandbox','--disable-gpu','--hide-scrollbars','--force-device-scale-factor=1',`--remote-debugging-port=${port}`,'--window-size=1920,1080','--user-data-dir=/tmp/claude-1000/s/735942757039/scratchpad/chrome-prof','about:blank'],{stdio:'ignore'});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
let tabs;
for(let i=0;i<50;i++){try{tabs=await (await fetch(`http://127.0.0.1:${port}/json`)).json();if(tabs.length)break}catch{}await sleep(200)}
const ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
await new Promise(r=>ws.onopen=r);
let id=0;const pend={};
ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id&&pend[m.id]){pend[m.id](m.result);delete pend[m.id]}};
const send=(method,params={})=>new Promise(r=>{const i=++id;pend[i]=r;ws.send(JSON.stringify({id:i,method,params}))});
await send('Page.enable');
await send('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
await send('Page.navigate',{url:'file://'+process.cwd()+'/index.html'});
for(let i=0;i<100;i++){const r=await send('Runtime.evaluate',{expression:'window.ready===true',returnByValue:true});if(r.result.value)break;await sleep(100)}
async function frame(t,file){
  await send('Runtime.evaluate',{expression:`render(${t})`});
  const r=await send('Page.captureScreenshot',{format:'png'});
  fs.writeFileSync(file,Buffer.from(r.data,'base64'));
}
if(mode==='stills'){fs.mkdirSync('stills',{recursive:true});for(const t of args.map(Number))await frame(t,`stills/t${t.toFixed(2)}.png`)}
if(mode==='all'){fs.mkdirSync('frames',{recursive:true});for(let f=0;f<600;f++)await frame(f/30,`frames/f${String(f).padStart(4,'0')}.png`)}
ws.close();chrome.kill();process.exit(0);
