const fs=require('fs'), readline=require('readline');
const witness=JSON.parse(fs.readFileSync(process.argv[2]));
const op=witness.ops,tables=(witness.tabs||[]).map(t=>t.flat().map(([y,q])=>q*2+y));
function run(word,last=false){
 if(witness.machine){let q=0,y=0,mask=0;for(let t=0;t<word.length;t++){let e=witness.machine[q][word[t]];q=e[1];y=(e[0]>>witness.channel)&1;mask|=y<<t;}return last?y:mask;}
 const s=new Uint32Array(4),v=new Uint8Array(7);let result=0;
 for(let t=0;t<word.length;t++){
  const x=word[t];for(let j=0;j<4;j++){const e=tables[j][4*s[j]+((x>>(2*j))&3)];s[j]=e>>1;v[j]=e&1;}
  for(let j=0;j<3;j++)v[4+j]=(op[j]>>(v[2*j]+2*v[2*j+1]))&1;
  result|=v[6]<<t;
 }return last ? v[6] : result;
}
readline.createInterface({input:process.stdin}).on('line',line=>{
 const q=JSON.parse(line);let out;
 if(q.mode==='slice'){
  const {lo,width,words,contexts,shift}=q,mask=(1<<lo)-1;
  out=contexts.map(c=>words.map(w=>run(w.map((v,t)=>{const b=c^shift[t];return (b&mask)|(v<<lo)|((b&~mask)<<width);}))));
 } else out=q.words.map(w=>run(w,q.mode==='last'));
 console.log(JSON.stringify(out));
});