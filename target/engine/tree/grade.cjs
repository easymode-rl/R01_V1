// Evaluator only. Each answer is [full grade, public grade], in fixed edit-slot order.
let publicCount, cells;
const readline = require('node:readline');
let m, stride, alphabet, words, labels, lut, powers;
const pop = new Uint8Array(512);
for (let i=1;i<512;i++) pop[i]=pop[i>>1]+(i&1);
function init(width) {
  m=width; stride=cells+m; alphabet=1<<m;
  powers=Array.from({length:stride+1},(_,i)=>3**i);
  const n=(1<<cells)*alphabet;
  lut=new Uint8Array(powers[stride]*n);
  for (let r=0;r<powers[stride];r++) {
    let code=r,pos=0,neg=0;
    for(let j=0;j<stride;j++){
      if(code%3===2)pos|=1<<j;
      if(code%3===0)neg|=1<<j;
      code=Math.floor(code/3);
    }
    for(let u=0;u<n;u++)lut[r*n+u]=+(pop[u&pos]>pop[u&neg]);
  }
}
function grade(rows) {
  const n=(1<<cells)*alphabet, t=new Uint8Array(n);
  for(let c=0;c<cells;c++){
    const base=rows[c]*n;
    for(let j=0;j<n;j++) t[j]|=lut[base+j]<<c;
  }
  let fixedHits=0;
  const counts=Array(publicCount/256).fill(0);
  for(let i=0;i<words.length;i++){
    let s=0;
    for(const x of words[i])s=t[(s<<m)|x];
    if((s>>(cells-1))===labels[i]){
      if(i<publicCount)counts[i>>>8]++;
      else fixedHits++;
    }
  }
  return [fixedHits,counts];
}
const lines=readline.createInterface({input:process.stdin});
lines.on('line',line=>{
  const [cmd,a,b,c,width,primarySize]=JSON.parse(line);
  let out;
  if(cmd==='init'){cells=width;init(a);words=b;labels=c;publicCount=primarySize;out=true;}
  else if(cmd==='add'){words.push(a);labels.push(b);out=true;}
  else if(cmd==='batch')out=a.map(grade);
  else if(cmd==='scan'){
    out=[grade(a)];
    for(let j=0;j<stride*cells;j++){
      const cell=Math.floor(j/stride), p=powers[j%stride], row=a[cell],old=Math.floor(row/p)%3;
      for(let d=1;d<=2;d++){a[cell]=row+(((old+d)%3)-old)*p;out.push(grade(a));}
      a[cell]=row;
    }
  }else throw Error(cmd);
  process.stdout.write(JSON.stringify(out)+'\n');
});
