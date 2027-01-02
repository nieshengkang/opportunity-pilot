// 阿航. Units are local to the rig, Y points up and +Z faces the observer.
import * as T from './three.module.js';

const V = T.Vector3;
const PI = Math.PI;
function add(group, obj, pos = [0,0,0], rot = [0,0,0]) {
  group.add(obj);
  obj.position.set(...pos);
  obj.rotation.set(...rot);
  return obj;
}
function group(parent, pos, rot) {
  return add(parent, new T.Group(), pos, rot);
}
function mesh(parent, geo, mat, pos, rot) {
  return add(parent, new T.Mesh(geo, mat), pos, rot);
}
// Lp superellipsoid, analytic tangent field to keep reflections continuous.
function pod(parent, material, center, radii, n=2, rot, resolution=50) {
  const geo = new T.BoxGeometry(2,2,2,resolution,resolution,resolution);
  const {position:p, normal:q} = geo.attributes;
  for (let i=0;i<p.count;i++) {
    const a=[p.getX(i),p.getY(i),p.getZ(i)];
    const norm = a.reduce((s,x)=>s+Math.abs(x)**n,0)**(1/n);
    p.setXYZ(i, ...a.map((x,j)=>x*radii[j]/norm));
    const v = new V(...a.map((x,j)=>Math.sign(x)*Math.abs(x)**(n-1)/radii[j])).normalize();
    q.setXYZ(i, v.x,v.y,v.z);
  }
  return mesh(parent,geo,material,center,rot);
}
function cord(parent, mat, radius, points) {
  const curve=new T.CatmullRomCurve3(points.map(p=>new V(...p)));
  mesh(parent,new T.TubeGeometry(curve,36,radius,20,false),mat);
  for(const p of [points[0],points.at(-1)]) pod(parent,mat,p,[radius,radius,radius],2,undefined,10);
}
function ring(parent, mat, r, tube, center, rot) {
  return mesh(parent,new T.TorusGeometry(r,tube,24,92),mat,center,rot);
}

function palette() {
  function coat(color,roughness,metalness=0,extra={}) {
    return new T.MeshStandardMaterial({color,roughness,metalness,...extra});
  }
  return {
    ivory:coat(0xf8faff,0.28,0.09),
    pearl:coat(0xc7d9f4,0.36,0.13),
    cobalt:coat(0x134cef,0.27,0.2),
    navy:coat(0x0b225f,0.3,0.2),
    gasket:coat(0x283d69,0.37,0.47),
    metal:coat(0xb7cde6,0.21,0.7),
    visor:coat(0x041231,0.21,0.42),
    amber:coat(0xffa107,0.24,0.15),
    eye:coat(0x58faff,0.26,0,{emissive:0x22eaff,emissiveIntensity:0.58}),
    lens:coat(0x5bdfff,0.13,0.4,{transparent:true,opacity:0.24}),
    iris:coat(0x47cbff,0.23,0.15),
  };
}

// Soft strip lights and a sky bounce. No textures or externally loaded data.
function studio(scene, renderer) {
  const set = new T.Scene();
  set.background=new T.Color(0x6078ac);
  function panel(x,y,z,w,h,intensity,color) {
    const plane=mesh(set,new T.PlaneGeometry(w,h),new T.MeshBasicMaterial({
      color:new T.Color(color).multiplyScalar(intensity),side:T.DoubleSide
    }),[x,y,z]);
    plane.lookAt(0,0,0);
  }
  panel(-4,6,3,5,3,5,0xfffdf8);
  panel(-5,3,6,2,3,2.1,0xe2efff);
  panel(6,4,-2,3,5,4,0xcedaff);
  panel(0,-6,0,10,10,0.36,0x567dff);
  panel(0,3,-4,8,2,3,0xb1e5ff);
  const pmrem=new T.PMREMGenerator(renderer);
  scene.environment=pmrem.fromScene(set,0.028,0.1,24,{size:128}).texture;
  scene.environmentIntensity=0.63;
  const sun=(p,c,i)=>add(scene,new T.DirectionalLight(c,i),p);
  sun([-5,6,4],0xfff8ed,1.95);
  sun([5,4,-3],0xb2dbff,1.9);
  sun([2,-2,4],0x86afff,0.48);
  add(scene,new T.HemisphereLight(0xf5f6ff,0x6f94ed,0.57));
  return pmrem;
}
function face(parent,m,pose) {
  pod(parent,m.ivory,[0,0,0],[1.04,0.82,0.91],2.53);
  pod(parent,m.pearl,[0,-0.014,0.39],[0.968,0.676,0.605],2.58);
  pod(parent,m.gasket,[0,-0.028,0.444],[0.937,0.642,0.571],2.58);
  pod(parent,m.visor,[0,-0.025,0.469],[0.914,0.618,0.583],2.58,undefined,72);
  for (const s of [-1,1]) {
    const eye=group(parent,[s*0.332,-0.009,1.035],[0,s*0.132,0]);
    if((pose==='greet' && s===-1) || pose==='deliver') {
      cord(eye,m.eye,0.044,[[-0.105,-0.018,0],[0,0.07,0],[0.105,-0.018,0]]);
    } else if(pose==='pause') {
      pod(eye,m.eye,[0,0.003,0],[0.116,0.043,0.046],2.66);
    } else {
      pod(eye,m.eye,[pose==='search'?-0.038:0,pose==='search'?-0.055:0,0],
          [0.087,pose==='search'&&s>0?0.126:0.166,0.048],2.56);
    }
    const ear=group(parent,[s*0.992,0.008,0],[0,s*PI/2,0]);
    pod(ear,m.navy,[0,0,0],[0.328,0.335,0.113],2.68);
    pod(ear,m.cobalt,[0,0,0.063],[0.307,0.311,0.13],2.64);
    pod(ear,m.ivory,[0,0,0.122],[0.234,0.235,0.096],2.7);
    pod(ear,m.amber,[0,0,0.219],[0.105,0.105,0.024],2.5);
  }
  cord(parent,m.eye,0.021,[[-0.095,-0.226,1.033],[0,-0.26,1.032],[0.095,-0.226,1.033]]);
  const antenna=group(parent,[0.24,0.756,-0.088],[0,0,pose==='greet'?-0.19:pose==='deliver'?-0.35:-0.56]);
  pod(antenna,m.cobalt,[0,0.012,0],[0.138,0.096,0.14],2.38);
  cord(antenna,m.metal,0.039,[[0,0.065,0],[0,0.336,0]]);
  pod(antenna,m.amber,[0,0.346,0],[0.133,0.133,0.133]);
}

function torso(parent,m,pose) {
  pod(parent,m.navy,[0,-0.748,0],[0.38,0.26,0.35]);
  pod(parent,m.pearl,[0,-0.952,0],[0.592,0.403,0.54],2.41);
  pod(parent,m.ivory,[0,-1.058,0],[0.594,0.41,0.563],2.23);
  pod(parent,m.cobalt,[0,-1.405,0],[0.344,0.12,0.347],2.46);
  pod(parent,m.iris,[0,-1.491,0],[0.252,0.056,0.247],2.47);
  // Folded navigation chevron.
  const mark=group(parent,[0,-1.102,0.548],[0.09,0,-0.17]);
  for(const s of [-1,1]) {
    cord(mark,m.cobalt,0.038,[[s*0.115,-0.061,0],[0,0.064,0]]);
    const angle={greet:s===1?0.71:0.05,search:s===1?-0.25:-0.41,deliver:-0.27}[pose];
    const sweep=pose==='deliver'?0.93:pose==='search'&&s<0?0.57:pose==='greet'&&s>0?0.6:0;
    const wing=group(parent,[s*0.517,-0.941,sweep?0.16:0],[0,-s*sweep,s*angle]);
    pod(wing,m.gasket,[s*0.04,0,0],[0.114,0.12,0.147],2.55);
    pod(wing,m.cobalt,[s*0.348,0,-0.057],[0.357,0.137,0.246],2.46,[0,s*0.32,0]);
    pod(wing,m.cobalt,[s*0.25,-0.156,0.012],[0.229,0.089,0.149],2.48,[0,s*0.33,0]);
  }
}
export function render(pose,size) {
  const renderer=new T.WebGLRenderer({alpha:true,antialias:true,preserveDrawingBuffer:true});
  renderer.setSize(size*2,size*2);
  renderer.toneMapping=T.NeutralToneMapping;
  renderer.toneMappingExposure=1.08;
  renderer.setClearColor(0x000000,0);
  const scene=new T.Scene();
  const env=studio(scene,renderer);
  const root=group(scene,[0,0,0],[0,pose==='search'?-0.23:-0.34,0]);
  const m=palette();
  const tilt={greet:[-0.08,0.065,0.115],search:[0.105,-0.025,0.102],deliver:[-0.125,0.055,-0.06]};
  const head=group(root,[0,0,0],tilt[pose]);
  face(head,m,pose);
  torso(root,m,pose);
  prop(root,m,pose);
  shade(root,head);
  const camera=new T.OrthographicCamera(-1,1,1,-1,0.01,32);
  camera.position.set(0,1.6,9);
  camera.lookAt(0,0,0);
  camera.updateMatrixWorld();
  root.updateMatrixWorld();
  const bounds=new T.Box3();
  const v=new V();
  root.traverse(obj=>{
    if(!obj.isMesh)return;
    const p=obj.geometry.attributes.position;
    const matrix=new T.Matrix4().multiplyMatrices(camera.matrixWorldInverse,obj.matrixWorld);
    for(let i=0;i<p.count;i++) bounds.expandByPoint(v.fromBufferAttribute(p,i).applyMatrix4(matrix));
  });
  const c=bounds.getCenter(new V());
  const span=bounds.getSize(new V());
  const r=Math.max(span.x,span.y)*0.544;
  Object.assign(camera,{left:c.x-r,right:c.x+r,top:c.y+r,bottom:c.y-r});
  camera.updateProjectionMatrix();
  renderer.render(scene,camera);
  const final=document.createElement("canvas");
  final.width=final.height=size;
  const ctx=final.getContext("2d");
  ctx.imageSmoothingQuality="high";
  ctx.drawImage(renderer.domElement,0,0,size,size);
  const data=final.toDataURL();
  env.dispose();
  renderer.dispose();
  renderer.forceContextLoss();
  return data;
}



// Smooth contact shading in rig coordinates, using analytical volumes.
function shade(root,head) {
  root.updateMatrixWorld();
  const worldToHead=head.matrixWorld.clone().invert();
  const worldToBody=root.matrixWorld.clone().invert();
  const antenna=head.children.at(-1);
  const worldToTip=antenna.matrixWorld.clone().invert();
  root.traverse(obj=>{
    if(!obj.isMesh)return;
    const body=obj.parent!==head && obj.parent.parent!==head && obj.parent.parent.parent!==head;
    const cap=obj.parent===head && obj.position.length()===0;
    if(!body && !cap)return;
    obj.material=obj.material.clone();
    obj.material.customProgramCacheKey=()=>cap?'cap':'body';
    obj.material.onBeforeCompile=shader=>{
      shader.uniforms.toHead={value:worldToHead};
      shader.uniforms.toBody={value:worldToBody};
      shader.uniforms.toTip={value:worldToTip};
      shader.vertexShader='varying vec3 worldP;\n'+shader.vertexShader.replace(
          '#include <project_vertex>','#include <project_vertex>\n worldP=(modelMatrix*vec4(transformed,1.)).xyz;');
      shader.fragmentShader='varying vec3 worldP; uniform mat4 toHead, toBody, toTip;\n'+shader.fragmentShader.replace(
        '#include <opaque_fragment>',`
          vec3 h = (toHead*vec4(worldP,1.)).xyz;
          vec3 b = (toBody*vec4(worldP,1.)).xyz;
          vec3 a = (toTip*vec4(worldP,1.)).xyz;
          float shell = length(h/vec3(1.04,0.82,0.91));
          float side = length(vec3(abs(h.x)-0.99,h.y,h.z));
          float neck = length(b-vec3(0.,-1.04,0.));
          float fade = ${cap ? `
            smoothstep(0.275,0.5,side)*0.42+0.58;
            fade *= 0.6+0.4*smoothstep(0.08,0.235,length(a));
            fade *= 0.71+0.29*smoothstep(0.4,0.62,neck);` : `
            0.48+0.52*smoothstep(1.0,1.52,shell);`}
          outgoingLight *= mix(vec3(0.025,0.055,0.102), vec3(1.),fade);
          #include <opaque_fragment>
        `);
    };
  });
}

// Atlas-specific props. Camera framing uses the complete new object bounds.
function prop(parent,m,pose) {
  if (pose==='greet') {
    // Two strokes above the wing and one tiny star beside the wink.
    const wave=group(parent,[1.34,-0.05,0.35],[0,0,0.09]);
    for (const i of [0,1]) {
      const r=.15+i*.155;
      cord(wave,m.amber,.041,[[r,.145,0],[r+.062,.035,0],[r+.073,-.098,0]]);
    }
    const gleam=group(parent,[-1.138,0.736,0.453],[0,-0.13,-0.1]);
    for(const a of [0,PI/2]) pod(gleam,m.amber,[0,0,0],[.056,.188,.057],1.6,[0,0,a]);
  }
  if (pose==='search') {
    // Archive case, document and hand lens.
    const folder=group(parent,[-.892,-.92,1.02],[.025,.18,.1]);
    pod(folder,m.cobalt,[0,.01,0],[.585,.43,.063],8);
    pod(folder,m.cobalt,[-.295,.4,0],[.28,.119,.061],6);
    pod(folder,m.pearl,[.025,.14,.076],[.48,.413,.029],9,[0,0,-.16]);
    pod(folder,m.ivory,[-.02,.16,.142],[.453,.43,.035],9,[0,0,.038]);
    for (const [x,y,l] of [[-.136,.45,.185],[.012,.335,.326]]) {
      cord(folder,m.iris,.025,[[x-l,y,.177],[x+l,y,.177]]);
    }
    pod(folder,m.cobalt,[0,-.085,.188],[.588,.359,.062],7,[-.1,0,0]);
    pod(folder,m.iris,[0,-.086,.222],[.568,.33,.074],7,[-.1,0,0]);
    const lens=group(folder,[.297,.033,.46],[.09,0,.67]);
    cord(lens,m.navy,.062,[[0,-.26,0],[0,-.61,0]]);
    cord(lens,m.amber,.075,[[0,-.412,0],[0,-.629,0]]);
    ring(lens,m.cobalt,.298,.061,[0,0,0]);
    ring(lens,m.metal,.266,.02,[0,0,.038]);
    pod(lens,m.lens,[0,0,0],[.259,.259,.059]);
    cord(lens,m.ivory,.016,[[-.18,.07,.045],[-.13,.148,.055],[-.068,.185,.055]]);
  }
  if (pose==='deliver') {
    // Sealed consignment with amber tape and a small waybill.
    const parcel=group(parent,[0,-1.107,1.005],[0,-.042,0]);
    pod(parcel,m.cobalt,[0,-.047,0],[.612,.423,.405],10);
    pod(parcel,m.navy,[0,.211,0],[.619,.035,.411],10);
    pod(parcel,m.iris,[0,.304,0],[.644,.09,.444],8);
    pod(parcel,m.amber,[0,.005,0],[.098,.408,.458],14);
    pod(parcel,m.amber,[0,-.217,0],[.098,.238,.42],11);
    const label=group(parcel,[.356,-.129,.406],[0,0,0]);
    pod(label,m.ivory,[0,0,0],[.142,.104,.015],7);
    for (const [x,l] of [[-.062,.044],[.015,.044],[.061,.044]]) {
      pod(label,m.navy,[x,.01,.016],[.012,l,.003],4);
    }
  }
}
