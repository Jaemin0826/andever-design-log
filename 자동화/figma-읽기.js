// use_figma로 실행한다. 읽기만 한다. 맨 위 세 값만 바꾼다.
// MODE 'page': NODE 안의 모든 요소 / 'components': NODE 안의 컴포넌트 원본. START는 이전 결과 첫 줄의 NEXT 값.
const NODE='__NODE__',MODE='__MODE__',START=0;
const root=await figma.getNodeByIdAsync(NODE);if(!root)return 'NOT_FOUND';let pg=root;while(pg.type!=='PAGE')pg=pg.parent;await figma.setCurrentPageAsync(pg);
const mx=figma.mixed,r=v=>typeof v==='number'?Math.round(v*10)/10:'mixed',hex=c=>'#'+[c.r,c.g,c.b].map(v=>Math.round(v*255).toString(16).padStart(2,'0')).join('');
const pt=a=>a===mx?'mixed':(a||[]).filter(f=>f.visible!==false).map(f=>(f.type==='SOLID'?hex(f.color):f.type==='IMAGE'?'img'+(f.imageHash||'').slice(0,8):f.type+(f.gradientStops||[]).map(s=>hex(s.color)).join(''))+(f.opacity<1?'/'+r(f.opacity):'')).join('+');
const val=n=>{if(!n.visible)return'HIDDEN';let v='';if(n.opacity<1)v+=' op'+r(n.opacity);const f='fills' in n?pt(n.fills):'';if(f)v+=' f'+f;if('strokes' in n&&n.strokes.length)v+=' s'+pt(n.strokes)+'@'+r(n.strokeWeight);if('cornerRadius' in n&&n.cornerRadius)v+=' r'+(n.cornerRadius===mx?[n.topLeftRadius,n.topRightRadius,n.bottomRightRadius,n.bottomLeftRadius].map(r).join(','):r(n.cornerRadius));if('effects' in n&&n.effects.length)v+=' fx'+n.effects.filter(e=>e.visible).map(e=>e.type[0]+r(e.radius)).join('+');
 if('layoutMode' in n&&n.layoutMode!=='NONE')v+=' '+n.layoutMode[0]+r(n.itemSpacing)+'p'+[n.paddingTop,n.paddingRight,n.paddingBottom,n.paddingLeft].map(r).join(',');if(n.type==='TEXT')v+=' t'+(n.fontName===mx?'mixed':n.fontName.style)+r(n.fontSize)+' "'+n.characters.replace(/\s+/g,' ')+'"';return v.trim()};
const size=n=>[n.x,n.y,n.width,n.height].map(r).join(' '),hash=s=>{let h=5381;for(let i=0;i<s.length;i++)h=(h*33^s.charCodeAt(i))>>>0;return h.toString(36)};
let all;if(MODE==='components')all=root.findAllWithCriteria({types:['COMPONENT']});else{all=[];const walk=n=>{all.push(n);if(n.visible!==false&&'children' in n)for(const c of n.children)walk(c)};root.type==='PAGE'?root.children.forEach(walk):walk(root)}
const out=[];let b=0,i=START;for(;i<all.length;i++){const n=all[i];let l;
 if(MODE==='components'){const k=n.findAll(()=>true);l=[n.id,'COMP',((n.parent.type==='COMPONENT_SET'?n.parent.name+' / ':'')+n.name).slice(0,90),r(n.width)+' '+r(n.height),val(n),'#'+hash(k.map(x=>x.type+x.name+size(x)+val(x)).join('|'))]}
 else{let m='';if(n.type==='INSTANCE'){const c=await n.getMainComponentAsync();if(c)m=' c'+c.id+'='+((c.parent&&c.parent.type==='COMPONENT_SET'?c.parent.name+' / ':'')+c.name).slice(0,70)}l=[n.id,n.type.slice(0,4),n.name.slice(0,30),size(n),val(n)+m,n.parent.id]}
 l=l.map(x=>String(x).replace(/[\t\n\r\u2028\u2029]/g,' ')).join('\t');b+=unescape(encodeURIComponent(l)).length+4;if(b>54000)break;out.push(l)}
return 'NEXT '+(i<all.length?i:'END')+' START '+START+' TOTAL '+all.length+'\n'+out.join('\n');
