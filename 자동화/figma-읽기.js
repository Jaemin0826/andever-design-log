// use_figma로 실행한다. 읽기만 한다. 맨 위 세 값만 바꾼다.
// MODE 'page': NODE 안의 화면 / 'components': NODE 안의 컴포넌트 원본. START는 이전 결과 첫 줄의 NEXT 값.
// 컴포넌트 안쪽은 원본과 다르게 고친 것(overrides)만 읽고, 결과는 압축해서 돌려준다. 푸는 일은 도우미.py가 한다.
const NODE='__NODE__',MODE='__MODE__',START=0;
const T0=Date.now();const root=await figma.getNodeByIdAsync(NODE);if(!root)return 'NOT_FOUND';let pg=root;while(pg.type!=='PAGE')pg=pg.parent;await figma.setCurrentPageAsync(pg);
const mx=figma.mixed,r=v=>typeof v==='number'?Math.round(v*10)/10:'mixed',hex=c=>'#'+[c.r,c.g,c.b].map(v=>Math.round(v*255).toString(16).padStart(2,'0')).join('');
const pt=a=>a===mx?'mixed':(a||[]).filter(f=>f.visible!==false).map(f=>(f.type==='SOLID'?hex(f.color):f.type==='IMAGE'?'img'+(f.imageHash||'').slice(0,8):f.type+(f.gradientStops||[]).map(s=>hex(s.color)).join(''))+(f.opacity<1?'/'+r(f.opacity):'')).join('+');
const val=n=>{if(!n.visible)return'HIDDEN';let v='';if(n.opacity<1)v+=' op'+r(n.opacity);const f='fills' in n?pt(n.fills):'';if(f)v+=' f'+f;if('strokes' in n&&n.strokes.length)v+=' s'+pt(n.strokes)+'@'+r(n.strokeWeight);if('cornerRadius' in n&&n.cornerRadius)v+=' r'+(n.cornerRadius===mx?[n.topLeftRadius,n.topRightRadius,n.bottomRightRadius,n.bottomLeftRadius].map(r).join(','):r(n.cornerRadius));if('effects' in n&&n.effects.length)v+=' fx'+n.effects.filter(e=>e.visible).map(e=>e.type[0]+r(e.radius)).join('+');
 if('layoutMode' in n&&n.layoutMode!=='NONE')v+=' '+n.layoutMode[0]+r(n.itemSpacing)+'p'+[n.paddingTop,n.paddingRight,n.paddingBottom,n.paddingLeft].map(r).join(',');if(n.type==='TEXT')v+=' t'+(n.fontName===mx?'mixed':n.fontName.style)+r(n.fontSize)+' "'+n.characters.replace(/\s+/g,' ')+'"';return v.trim()};
const size=n=>[n.x,n.y,n.width,n.height].map(r).join(' '),hash=s=>{let h=5381;for(let i=0;i<s.length;i++)h=(h*33^s.charCodeAt(i))>>>0;return h.toString(36)},cl=x=>String(x).replace(/[\t\n\r\u2028\u2029\u00a6]/g,' ');
const comp=async n=>{const c=await n.getMainComponentAsync();return c?' c'+c.id+'='+((c.parent&&c.parent.type==='COMPONENT_SET'?c.parent.name+' / ':'')+c.name).slice(0,90):''};
let all=[];if(MODE==='components')all=root.findAllWithCriteria({types:['COMPONENT']});else{const walk=n=>{all.push(n);if(n.visible!==false&&n.type!=='INSTANCE'&&'children' in n)for(const c of n.children)walk(c)};root.type==='PAGE'?root.children.forEach(walk):walk(root)}
const T1=Date.now();
const row=async n=>{if(MODE==='components'){const k=n.findAll(()=>true);return[n.id,'COMP',((n.parent.type==='COMPONENT_SET'?n.parent.name+' / ':'')+n.name).slice(0,90),r(n.width)+' '+r(n.height),val(n),'#'+hash(k.map(x=>x.type+x.name+size(x)+val(x)).join('|'))].map(cl).join('\t')}
 let m='',ov='';if(n.type==='INSTANCE'&&n.visible){m=await comp(n);ov=(await Promise.all(n.overrides.filter(o=>o.id!==n.id).map(async o=>{const x=await figma.getNodeByIdAsync(o.id);return x?cl(o.id.slice(n.id.length+(n.id[0]==='I'?1:2))+'~'+x.name.slice(0,30)+'~'+val(x)+(x.type==='INSTANCE'&&x.visible?await comp(x):'')):''}))).filter(Boolean).join('\u00a6')}
 return[n.id,n.type.slice(0,4),n.name.slice(0,30),size(n),val(n)+m,n.parent.id].map(cl).join('\t')+'\t'+ov};
// LZW 압축: 9~16비트
const buf=[];let acc=0,nb=0,w=9,next=257,dict=new Map(),cur=-1,raw=0;const put=c=>{acc=acc*(2**w)+c;nb+=w;while(nb>=8){nb-=8;const d=2**nb;buf.push(Math.floor(acc/d));acc%=d}};
const byte=b=>{raw++;if(cur<0){cur=b;return}const k=cur*256+b,g=dict.get(k);if(g!==undefined){cur=g;return}put(cur);dict.set(k,next++);if(next>2**w&&w<16)w++;if(next>=65535){put(b);put(256);dict=new Map();next=257;w=9;cur=-1;return}cur=b};
const utf=s=>{for(const ch of s){const c=ch.codePointAt(0);if(c<128)byte(c);else if(c<2048){byte(192|c>>6);byte(128|c&63)}else if(c<65536){byte(224|c>>12);byte(128|c>>6&63);byte(128|c&63)}else{byte(240|c>>18);byte(128|c>>12&63);byte(128|c>>6&63);byte(128|c&63)}}};
let i=START;while(i<all.length&&buf.length<41000&&Date.now()-T0<40000){const B=await Promise.all(all.slice(i,i+40).map(row));for(const l of B)utf(l+'\n');i+=B.length}
if(cur>=0)put(cur);if(nb)buf.push(acc*2**(8-nb));
return 'NEXT '+(i<all.length?i:'END')+' START '+START+' TOTAL '+all.length+' LZW '+raw+' ms '+(T1-T0)+'+'+(Date.now()-T1)+'\n'+figma.base64Encode(new Uint8Array(buf));
