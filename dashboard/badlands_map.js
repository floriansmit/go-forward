export default function ({parentElement, data, setTriggerValue}) {
  const ui = parentElement.querySelector(".map-tools");
  const canvas = ui.querySelector("canvas");
  const tool = ui.querySelector("select");
  const value = ui.querySelector("[name=value]");
  const radius = ui.querySelector("[name=radius]");
  const status = ui.querySelector("output");
  const ctx = canvas.getContext("2d");
  const {xs,ys,grid,nx,ny,units} = data;
  const aspect=(xs[1]-xs[0])/(ys[1]-ys[0]);
  canvas.width=Math.max(1,Math.round(Math.min(780,330*aspect)));
  canvas.height=Math.max(1,Math.round(Math.min(330,780/aspect)));
  // Canvas rows run down the page; model northing increases upward.
  const pixels = document.createElement("canvas");
  pixels.width=nx; pixels.height=ny;
  const pc=pixels.getContext("2d"), img=pc.createImageData(nx,ny);
  const low=Math.min(...grid), high=Math.max(...grid);
  const stops=[[38,57,105],[48,126,150],[120,175,145],[221,202,130],[170,100,66]];
  grid.forEach((v,i)=>{
    const t=high===low?2:4*(v-low)/(high-low), a=Math.min(3,Math.floor(t)), f=t-a;
    const o=4*((ny-1-Math.floor(i/nx))*nx+i%nx);
    for(let k=0;k<3;k++)img.data[o+k]=Math.round(stops[a][k]*(1-f)+stops[a+1][k]*f);
    img.data[o+3]=255;
  });
  pc.putImageData(img,0,0);
  ui.querySelector(".extent").textContent=
    "E "+xs.join(" – ")+" m · N "+ys.join(" – ")+" m · Preview range "+low.toPrecision(4)+" to "+high.toPrecision(4)+" "+units;
  radius.value=String(data.defaultRadius);
  let picks=[],down=false;
  const brush=()=>tool.value.startsWith("Brush");
  const vertex=()=>tool.value==="Interpolate picks"||tool.value==="Polygon fill";
  function repaint() {
    ctx.drawImage(pixels,0,0,canvas.width,canvas.height);
    ctx.strokeStyle="#fff";ctx.fillStyle="#182736";ctx.lineWidth=2;
    ctx.beginPath();
    picks.forEach(([x,y,v],i)=>{
      const px=(x-xs[0])/(xs[1]-xs[0])*canvas.width, py=(ys[1]-y)/(ys[1]-ys[0])*canvas.height;
      if(tool.value==="Interpolate picks"){
        ctx.fillRect(px-3,py-3,6,6);ctx.fillStyle="white";ctx.fillText(String(v),px+5,py-4);ctx.fillStyle="#182736";
      }else if(!i){ctx.moveTo(px,py);ctx.fillRect(px-2,py-2,4,4);}else ctx.lineTo(px,py);
    });
    if(tool.value==="Polygon fill"&&picks.length>2){ctx.closePath();ctx.fillStyle="rgba(255,255,255,.2)";ctx.fill();}
    ctx.stroke();
  }
  const pos=e=>{
    const r=canvas.getBoundingClientRect();
    const u=Math.min(1,Math.max(0,(e.clientX-r.left)/r.width)), v=Math.min(1,Math.max(0,(e.clientY-r.top)/r.height));
    return [xs[0]+u*(xs[1]-xs[0]),ys[1]-v*(ys[1]-ys[0]),value.valueAsNumber];
  };
  function reset(){
    picks=[];down=false;repaint();
    status.textContent=brush()?"Drag a stroke, then apply.":tool.value==="Interpolate picks"?
      "Set a value before each click, then apply to interpolate the grid.":tool.value==="Polygon fill"?
      "Click at least three boundary vertices, then apply.":"Applies to the whole map.";
    radius.disabled=!(brush()||tool.value==="Smooth");value.disabled=tool.value==="Smooth";
  }
  tool.onchange=reset;
  canvas.onpointerdown=e=>{
    if(!brush()&&!vertex())return;
    if(!Number.isFinite(value.valueAsNumber)){status.textContent="Enter a numeric value first.";return;}
    if(brush())picks=[];
    picks.push(pos(e));down=brush();canvas.setPointerCapture(e.pointerId);repaint();
  };
  canvas.onpointermove=e=>{
    const point=pos(e), [x,y]=point;
    const i=Math.round((x-xs[0])/(xs[1]-xs[0])*(nx-1)), j=Math.round((y-ys[0])/(ys[1]-ys[0])*(ny-1));
    ui.querySelector(".cursor").textContent="E "+x.toFixed(1)+" m · N "+y.toFixed(1)+" m · "+grid[j*nx+i].toPrecision(5)+" "+units;
    if(down){picks.push(point);repaint();}
  };
  canvas.onpointerup=canvas.onpointercancel=()=>{down=false;};
  ui.querySelector(".clear").onclick=reset;
  ui.querySelector(".apply").onclick=()=>{
    if((brush()&&!picks.length)||(tool.value==="Polygon fill"&&picks.length<3)||(tool.value==="Interpolate picks"&&!picks.length)){
      status.textContent="Complete the drawing first.";return;}
    if(!Number.isFinite(value.valueAsNumber)||!Number.isFinite(radius.valueAsNumber)||radius.valueAsNumber<=0){
      status.textContent="Enter a numeric value and positive radius.";return;}
    setTriggerValue("edit",{tool:tool.value,value:value.valueAsNumber,radius:radius.valueAsNumber,points:picks});
    status.textContent="Applying…";
  };
  reset();
}
