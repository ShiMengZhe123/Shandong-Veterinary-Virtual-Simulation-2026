
import {mkdirSync,writeFileSync,realpathSync} from 'node:fs';
import {resolve,dirname} from 'node:path';
import {pathToFileURL} from 'node:url';

const project=realpathSync(resolve(import.meta.dirname,'../..'));
const app=resolve(project,'01_软件系统/宠物医院漫游虚拟仿真/web');
const out=resolve(app,'assets/architecture');
mkdirSync(out,{recursive:true});
if(realpathSync(out)!==out)throw Error('Invalid output directory');
const T=await import(pathToFileURL(resolve(app,'vendor/three.module.js')));
const palette={
  pine:{c:'#b78757',r:.68},fixture:{c:'#e7ece7',r:.29,m:.12},
  jade:{c:'#2c6664',r:.51},green:{c:'#698b76',r:.82},cloth:{c:'#507873',r:.9},
  cream:{c:'#e8e4d7',r:.58},ink:{c:'#1b333b',r:.72},steel:{c:'#9aadb1',r:.32,m:.57},
  pale:{c:'#b2cec9',r:.57},glass:{c:'#c5e3e4',r:.14,m:.08,alpha:.29},
  navy:{c:'#304964',r:.56},plum:{c:'#775d77',r:.67},clay:{c:'#a38564',r:.76},
  white:{c:'#f3f4e9',r:.47},amber:{c:'#c79648',r:.63},
  soil:{c:'#423b34',r:.98},leaf:{c:'#4b775a',r:.74},leafLight:{c:'#729370',r:.79},
  light:{c:'#fff4d9',r:.42,emissive:'#c9b28a'}, bronze:{c:'#726452',r:.44,m:.52},
  walnut:{c:'#866b54',r:.69}, soft:{c:'#c2c5bd',r:.76}, rubber:{c:'#505653',r:.89}
};
let scene=[], footprints=[];
const footprint=(x,z,w,d)=>footprints.push([x,z,w,d]);
function model(name,geometry,finish,pos,[rx,ry,rz]=[0,0,0]){
  const rotation=new T.Quaternion().setFromEuler(new T.Euler(rx,ry,rz));
  const matrix=new T.Matrix4().compose(new T.Vector3(...pos),rotation,new T.Vector3(1,1,1));
  geometry.applyMatrix4(matrix);
  scene.push({name,geometry,finish});
}
function rounded(name,x,y,z,w,h,d,finish,bevel=.018){
  const b=Math.min(bevel,w*.2,h*.2,d*.2);
  const shape=new T.Shape().moveTo(-w/2+b,-h/2+b);
  shape.lineTo(w/2-b,-h/2+b);shape.lineTo(w/2-b,h/2-b);shape.lineTo(-w/2+b,h/2-b);shape.closePath();
  const g=new T.ExtrudeGeometry(shape,{depth:d-2*b,steps:1,bevelEnabled:true,bevelSegments:3,bevelThickness:b,bevelSize:b});
  g.translate(0,0,-d/2+b);
  model(name,g,finish,[x,y,z]);
}
function board(name,x,y,z,w,h,d,finish){
  model(name,new T.BoxGeometry(w,h,d),finish,[x,y,z]);
}
function tube(name,top,bottom,r1,r2,finish){
  const direction=new T.Vector3(...top).sub(new T.Vector3(...bottom));
  const geometry=new T.CylinderGeometry(r1,r2,direction.length(),12);
  geometry.applyQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0,1,0),direction.normalize()));
  model(name,geometry,finish,top.map((v,i)=>(v+bottom[i])/2));
}
function cabinet(name,x,z,w,h,d,finish,front=1,mode='drawers'){
  footprint(x,z,w+.055,d+.10);
  const f=z+front*(d/2+.011);
  rounded(name+'-carcass',x,h/2+.045,z,w,h-.09,d,finish);
  for(const sign of [-1,1])for(const depth of [-1,1])
    tube(name+'-leg',[x+sign*(w*.42),.10,z+depth*d*.33],[x+sign*w*.42,0,z+depth*d*.33],.018,.016,'steel');
  rounded(name+'-worktop',x,h-.024,z,w+.043,.043,d+.032,'cream',.012);
  if(mode==='drawers'){
    for(let i=0;i<3;i++){
      const y=.14+(h-.20)*(i+.5)/3;
      rounded(name+'-drawer-'+i,x,y,f,w-.062,(h-.22)/3-.007,.031,'cream',.007);
      tube(name+'-pull',[x-.075,y+.035,f+front*.025],[x+.075,y+.035,f+front*.025],.008,.008,'steel');
    }
  }else{
    for(const sign of [-1,1]){
      rounded(name+'-door',x+sign*w*.234,h*.515,f,w*.457,h-.20,.032,'cream',.009);
      const anchor=x+sign*.07;
      tube(name+'-pull',[anchor,h*.66,f+front*.03],[anchor,h*.46,f+front*.03],.008,.008,'steel');
    }
  }
}
function seat(x,z,finish){
  footprint(x,z,.55,.53);
  for(const side of [-1,1]){
    tube('chair-front-leg',[x+side*.215,.44,z+.14],[x+side*.25,0,z+.21],.024,.020,'steel');
    tube('chair-back-leg',[x+side*.215,.72,z-.17],[x+side*.25,0,z-.21],.023,.019,'steel');
    tube('chair-arm',[x+side*.246,.63,z+.20],[x+side*.246,.63,z-.18],.023,.023,'pine');
  }
  rounded('chair-shell',x,.415,z,.54,.071,.51,'pine',.026);
  rounded('chair-seat',x,.467,z,.478,.085,.463,finish,.033);
  rounded('chair-back',x,.745,z-.198,.49,.44,.091,finish,.035);
}
function planter(x,z,scale=1){
  footprint(x,z,.43*scale,.43*scale);
  model('plant-pot',new T.CylinderGeometry(.21*scale,.16*scale,.36*scale,24),'cream',[x,.18*scale,z]);
  model('plant-soil',new T.CircleGeometry(.195*scale,24),'soil',[x,.357*scale,z],[-Math.PI/2,0,0]);
  for(let i=0;i<9;i++){
    const a=i*2.39,r=(.16+(i%3)*.05)*scale;
    const top=[x+Math.cos(a)*r,(.65+(i%5)*.103)*scale,z+Math.sin(a)*r];
    tube('plant-stem',top,[x,.31*scale,z],.009,.011,'leaf');
    const g=new T.SphereGeometry(1,10,7).scale(.092*scale,.21*scale,.036*scale);
    model('plant-leaf',g,i%2?'leaf':'leafLight',top,[Math.sin(a)*.48,a,Math.cos(a)*.55]);
  }
}
function frame(name,x,y,z,w,h,style,front){
  const zface=z+front*.025;
  rounded(name+'-frame',x,y,z,w,h,.045,'pine',.009);
  board(name+'-field',x,y,zface,w-.052,h-.052,.012,'cream');
  const q=zface+front*.011;
  board(name+'-header',x,y+h*.305,q,w*.71,h*.09,.014,style);
  board(name+'-illustration',x-w*.21,y-h*.02,q,w*.26,h*.36,.014,'pale');
  for(let n=0;n<4;n++)board(name+'-text-line',x+w*.134,y+h*(.11-n*.092),q,w*(.37-n*.04),.013,.013,'steel');
  board(name+'-footer',x,y-h*.327,q,w*.70,.015,.014,style);
}
function light(x,z,width,depth){
  rounded('ceiling-light-housing',x,3.105,z,width,.10,depth,'fixture',.021);
  rounded('ceiling-light-diffuser',x,3.047,z,width-.078,.030,depth-.076,'light',.007);
}
function exportGLB(id,directory=out){
  const chunks=[],views=[],accessors=[],meshes=[],materials=[],nodes=[];
  let length=0;
  function add(values,type,arity){
    const data=Buffer.from(values.buffer,values.byteOffset,values.byteLength);
    const offset=length;
    const pad=(4-data.length%4)%4;
    chunks.push(data,Buffer.alloc(pad));length+=data.length+pad;
    const access={bufferView:views.length,componentType:5126,type,count:values.length/arity};
    views.push({buffer:0,byteOffset:offset,byteLength:data.length,target:34962});
    if(type==='VEC3'&&accessors.length%2===0){
      access.min=[Infinity,Infinity,Infinity];access.max=[-Infinity,-Infinity,-Infinity];
      for(let i=0;i<values.length;i++){
        const j=i%3;
        access.min[j]=Math.min(access.min[j],values[i]);
        access.max[j]=Math.max(access.max[j],values[i]);
      }
    }
    accessors.push(access);
    return accessors.length-1;
  }
  for(const [finish,spec] of Object.entries(palette)){
    const group=scene.filter(item=>item.finish===finish);
    if(!group.length)continue;
    const position=[],normal=[];
    for(const {geometry} of group){
      const g=geometry.index?geometry.toNonIndexed():geometry;
      for(const value of g.getAttribute('position').array)position.push(value);
      for(const value of g.getAttribute('normal').array)normal.push(value);
    }
    const attributes={POSITION:add(Float32Array.from(position),'VEC3',3),NORMAL:add(Float32Array.from(normal),'VEC3',3)};
    const color=new T.Color(spec.c);
    const mat={name:finish,pbrMetallicRoughness:{baseColorFactor:[color.r,color.g,color.b,spec.alpha??1],
      roughnessFactor:spec.r,metallicFactor:spec.m??0}};
    if(spec.alpha)Object.assign(mat,{alphaMode:'BLEND',doubleSided:true});
    if(spec.emissive)mat.emissiveFactor=new T.Color(spec.emissive).toArray();
    meshes.push({name:finish,primitives:[{attributes,material:materials.length}]});
    materials.push(mat);
    nodes.push({name:id+'_'+finish,mesh:meshes.length-1});
  }
  const bin=Buffer.concat(chunks,length);
  const info={asset:{version:'2.0',generator:'Veterinary simulation in-project scene source'},
    scene:0,scenes:[{nodes:nodes.map((_,i)=>i)}],nodes,meshes,materials,accessors,bufferViews:views,buffers:[{byteLength:bin.length}],
    extras:{purpose:'方案型仿真场景构件，模型尺寸待校方核定',parts:scene.map(item=>item.name),footprints}};
  const source=Buffer.from(JSON.stringify(info));
  const json=Buffer.concat([source,Buffer.alloc((4-source.length%4)%4,32)]);
  const header=Buffer.alloc(12),j=Buffer.alloc(8),b=Buffer.alloc(8);
  header.write('glTF');header.writeUInt32LE(2,4);header.writeUInt32LE(28+json.length+bin.length,8);
  j.writeUInt32LE(json.length);j.write('JSON',4);
  b.writeUInt32LE(bin.length);b.write('BIN\0',4);
  const file=resolve(directory,id+'.glb');
  if(realpathSync(directory)!==directory)throw Error('Invalid asset output directory');
  writeFileSync(file,Buffer.concat([header,j,json,b,bin]));
  console.log(id,scene.length,meshes.length,Math.round(accessors.filter((_,i)=>i%2===0).reduce((sum,a)=>sum+a.count/3,0)));
  scene=[];
  footprints=[];
}

// Common space. Y is up. Fixtures use measured design coordinates in metres.
for(const [x,z,finish] of [[-2.23,2.18,'cloth'],[-2.23,2.84,'green'],[1.93,.04,'cloth'],[2.59,.04,'cloth']])seat(x,z,finish);
planter(2.23,1.28,.88);
planter(-2.36,4.33,1.05);
cabinet('pet-care-showcase',4.30,4.61,.95,.81,.58,'jade',-1,'doors');
cabinet('pet-supply-display',4.24,-1.53,1.30,1.02,.40,'jade',1,'doors');
for(let i=0;i<4;i++){
  const x=3.79+i*.30;
  rounded('boxed-care-product',x,1.11,-1.55,.18,.18,.15,i%2?'pale':'cream',.015);
  board('product-label',x,1.13,-1.465,.11,.046,.012,i%2?'jade':'navy');
}
rounded('reception-sign-back',-1.89,2.51,-1.841,1.88,.52,.055,'jade',.018);
frame('visitor-information',1.80,1.28,-1.87,1.14,.72,'jade',1);
// Parked sliding glass leaves flank the opening without narrowing its clear span.
for(const side of [-1,1]){
  const z=3.2+side*1.08;
  board('entry-glazing',-2.85,1.16,z,.032,2.23,.42,'glass');
  for(const dz of [-.235,.235])board('sash-stile',-2.86,1.16,z+dz,.066,2.24,.036,'steel');
  for(const y of [.052,2.27])board('sash-rail',-2.86,y,z,.067,.041,.49,'steel');
  tube('pull-handle',[-2.81,1.22,z-side*.14],[-2.81,.93,z-side*.14],.013,.013,'steel');
}
for(let i=0;i<12;i++)board('reception-timber-fin',-2.55+i*.18,1.52,-1.852,.03,.91,.067,'pine');
light(-.32,1.55,2.5,.62);
light(1.73,3.6,1.85,.45);
for(const x of [7.2,13.15,19.2])light(x,1.43,2.10,.5);
// Upper glazing/wall rail marks the public circulation zone without encroaching into the door.
for(const x of [-2.67,2.68,8.67,14.67,20.67,26.67]){
  board('corridor-wall-rail',x,.99,-1.867,.39,.065,.060,'pine');
}
// Reception wall framing, recessed wooden display shelves and entry hardware.
for(const x of [-2.68,-1.09])board('reception-wall-end-post',x,1.52,-1.817,.041,1.16,.083,'walnut');
for(const y of [.947,2.106])board('reception-wall-edge-rail',-1.885,y,-1.819,1.63,.045,.088,'walnut');
for(const x of [3.66,4.82]){
  rounded('display-upright',x,1.386,-1.659,.046,.74,.042,'bronze',.005);
  for(const y of [1.21,1.46])rounded('display-bracket',x,y,-1.543,.043,.043,.245,'steel',.006);
}
for(const y of [1.25,1.50])rounded('recessed-supply-shelf',4.24,y,-1.601,1.17,.036,.258,'pine',.008);
for(const x of [3.81,4.10,4.38,4.67]){
  rounded('display-box',x,1.60,-1.615,.119,.160,.112,'cream',.015);
  board('display-box-band',x,1.606,-1.555,.088,.040,.010,'jade');
}
for(const z of [2.374,4.026]){
  rounded('entry-anchor-cover',-2.865,2.45,z,.26,.055,.26,'steel',.008);
}
rounded('entry-sliding-door-track',-2.865,2.433,3.2,.21,.089,2.38,'steel',.013);
for(const z of [2.55,3.85])board('glass-visibility-band',-2.810,1.14,z,.008,.041,.270,'pale');
exportGLB('reception');

const suites=[
  ['canine',0,-7.54,'jade','doors','犬科'],['feline',6,-7.54,'plum','drawers','猫科'],
  ['exotic',12,-7.54,'green','doors','异宠'],['tcm',18,-7.54,'clay','drawers','中兽医'],
  ['surgery',24,-7.54,'navy','doors','手术'],
  ['pharmacy',0,11.51,'green','doors','药房'],['lab',6,11.51,'jade','drawers','化验'],
  ['imaging',12,11.51,'navy','doors','影像'],['ward',18,11.51,'jade','doors','住院'],
  ['grooming',24,11.51,'plum','drawers','美容']
];
for(const [id,x,z,accent,mode] of suites){
  const front=z<0?1:-1;
  const wall=z+front*.30;
  const center=x+(id==='pharmacy'?-.05:id==='imaging'?.06:0);
  frame('room-information',center-.82,1.88,wall, .95,.64,accent,front);
  frame('room-workflow',center+.87,1.87,wall,.76,.62,accent,front);
  const inset=z<0?-4.87:7.72;
  light(x-.94,inset,1.66,.35);light(x+.94,inset,1.66,.35);
  if(['canine','feline','exotic','tcm','surgery','lab','ward','grooming'].includes(id)){
    const offset={canine:-2.14,feline:2.16,exotic:2.2,tcm:-2.17,surgery:1.86,lab:-.94,ward:1.28,grooming:-1.09}[id];
    const cabinetZ=z+front*.43;
    cabinet(id+'-auxiliary-cabinet',x+offset,cabinetZ,.76,.78,.34,accent,front,mode);
    if(id==='feline'||id==='exotic'){
      rounded(id+'-covered-compartment',x+offset,.98,cabinetZ,.60,.37,.30,accent,.05);
      for(let i=0;i<5;i++)tube('compartment-grille',[x+offset+(i-2)*.078,1.074,cabinetZ+front*.161],
        [x+offset+(i-2)*.078,.892,cabinetZ+front*.161],.007,.007,'steel');
    }
    if(id==='tcm')for(let i=0;i<3;i++)
      model('cup-storage',new T.CylinderGeometry(.059,.071,.076,18),'cream',[x+offset+(i-1)*.16,.819,cabinetZ]);
    if(id==='ward')for(let i=0;i<3;i++)
      board('care-chart-divider',x+offset+(i-1)*.13,.91,cabinetZ,.027,.23,.18,'pale');
  }
  if(id==='pharmacy'){
    frame('pharmacy-resource',x,1.22,wall,.64,.39,accent,front);
    for(let i=0;i<3;i++)board('cabinet-wall-rail',x+(i-1)*.42,.77,wall,.34,.045,.028,'steel');
  }
  if(id==='imaging'){
    rounded('switch-faceplate',x+2.64,1.20,8.01,.065,.15,.11,'cream',.011);
    for(const y of [1.17,1.22])model('status-indicator',new T.SphereGeometry(.022,12,8),'amber',[x+2.598,y,8.01]);
  }
  // Room-specific interior elements stay against existing walls and out of door aisles.
  if(id==='imaging'){
    for(const y of [.96,1.54]){
      rounded('cable-service-raceway',x+2.832,y,10.44,.062,.054,1.78,'steel',.009);
      for(let i=0;i<5;i++)rounded('raceway-retaining-clip',x+2.791,y,9.74+i*.35,.037,.074,.032,'ink',.004);
    }
    rounded('imaging-observation-window-frame',x-.85,1.91,5.118,.49,.48,.062,'navy',.012);
    rounded('imaging-observation-pane',x-.85,1.91,5.153,.407,.397,.018,'glass',.003);
  }
  if(id==='surgery'){
    for(let i=0;i<4;i++)rounded('flush-wall-ceiling-panel',x+(i-1.5)*.48,2.22,-7.832,.466,1.58,.031,'white',.008);
    rounded('surgery-coving',x,3.085,-7.781,4.91,.096,.128,'pale',.035);
    for(const dx of [-1.08,1.08])rounded('clean-equipment-rail',x+dx,1.22,-7.733,1.03,.075,.078,'steel',.008);
  }
  if(id==='canine'||id==='feline'||id==='exotic'||id==='tcm'){
    const offset={canine:2.06,feline:-2.01,exotic:-1.99,tcm:2.04}[id];
    const material={canine:'jade',feline:'plum',exotic:'green',tcm:'walnut'}[id];
    rounded('wall-mounted-instrument-board',x+offset,1.34,-7.770,.66,.48,.030,material,.009);
    for(let i=0;i<4;i++)tube('tool-hanger', [x+offset+(i-1.5)*.13,1.39,-7.745],
      [x+offset+(i-1.5)*.13,1.39,-7.683],.012,.012,'steel');
    if(id==='feline'||id==='exotic'){
      rounded('washable-enclosure-shelf',x+offset,1.066,-7.72,.76,.048,.215,'cream',.008);
      for(const dx of [-.30,.30])rounded('shelf-bracket',x+offset+dx,.992,-7.748,.032,.106,.091,'steel',.007);
    }
    if(id==='tcm')for(let i=0;i<3;i++)rounded('wood-case-divider',x+offset+(i-1)*.15,1.295,-7.735,.024,.128,.036,'pine',.005);
  }
  if(id==='lab'){
    rounded('laboratory-splashback',x+1.64,1.125,11.746,1.83,.38,.030,'pale',.006);
    for(let i=0;i<6;i++)rounded('lab-storage-bin',x+1.64+(i-2.5)*.16,1.518,11.631,.133,.154,.145,'cream',.012);
    rounded('wall-bin-shelf',x+1.64,1.43,11.640,1.11,.038,.192,'steel',.007);
  }
  if(id==='pharmacy'){
    for(const y of [1.34,1.64,1.94]){
      rounded('pharmacy-storage-rail',x+1.65,y,11.72,1.35,.049,.299,'steel',.012);
      for(let i=0;i<5;i++)rounded('pharmacy-lidded-storage',x+1.65+(i-2)*.22,y+.093,11.70,.169,.146,.20,
        i%2?'pale':'cream',.013);
    }
  }
  if(id==='ward'){
    for(const dx of [-.53,.53]){
      rounded('care-record-pocket',x+dx,1.20,11.77,.285,.292,.054,'pale',.017);
      board('care-sheet',x+dx,1.258,11.734,.222,.256,.008,'white');
      for(let i=0;i<4;i++)board('care-sheet-rule',x+dx,1.24+i*.033,11.728,.168,.008,.006,'steel');
    }
  }
  if(id==='grooming'){
    for(const xbar of [-.86,.86])rounded('wash-zone-splashback',x+xbar,1.40,11.775,1.57,1.01,.036,'pale',.007);
    tube('wall-towel-rail',[x-.83,1.28,11.68],[x-.17,1.28,11.68],.021,.021,'steel');
    for(const xx of [-.83,-.17])tube('rail-standoff',[x+xx,1.28,11.77],[x+xx,1.28,11.68],.016,.016,'steel');
  }
  exportGLB(id);
}

if(process.argv.includes('--furniture')){
  const destination=resolve(project,'02_三维模型/04_家具及辅助陈设');
  mkdirSync(destination,{recursive:true});
  for(const [name,make] of [
    ['F01-waiting-chair',()=>seat(0,0,'cloth')],
    ['F02-planter',()=>planter(0,0,1.05)],
    ['F03-care-display',()=>cabinet('pet-supply-display',0,0,1.30,1.02,.40,'jade',1,'doors')],
    ['F04-clinic-cabinet',()=>cabinet('clinic-auxiliary-cabinet',0,0,.76,.78,.34,'jade',1,'drawers')],
    ['F05-ceiling-light',()=>light(0,0,1.85,.45)],
    ['F06-info-board',()=>frame('room-information',0,0,0,.95,.64,'jade',1)]
  ]){
    make();
    if(name.startsWith('F05'))for(const part of scene)part.geometry.translate(0,-3.1,0);
    exportGLB(name,destination);
  }
}
