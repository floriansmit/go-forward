"""Local Plotly renderer that preserves camera state across Streamlit reruns.

st.plotly_chart currently includes the figure spec in its element identity,
which remounts a changed mesh and loses its camera despite Plotly uirevision.
This inline v2 component keeps the camera in the browser, without Python
reruns on every drag. Plotly is bundled from the installed Python package,
so no CDN or network access is needed by the viewer.
"""

import streamlit as st
from plotly.offline import get_plotlyjs

_JS = (
    get_plotlyjs()
    + """
export default async function ({data, parentElement}) {
  const plot = parentElement.querySelector('.grid-plot');
  const spec = JSON.parse(data.figure);
  const storageKey = 'go-forward-grid-camera:geodecision-nav-v2:' + data.camera_key + ':' + data.revision;
  const planView = spec.layout.dragmode === 'pan';
  const projectionType = planView ? 'orthographic' : 'perspective';
  const initialCamera = structuredClone(spec.layout.scene?.camera || {
    eye:{x:1.25,y:1.25,z:1.25}, center:{x:0,y:0,z:0}, up:{x:0,y:0,z:1}
  });
  initialCamera.projection = {type:projectionType};
  spec.layout.dragmode = planView ? 'pan' : 'orbit';
  let camera;
  try { camera = JSON.parse(sessionStorage.getItem(storageKey)); } catch (_) {}
  spec.layout.scene.camera = camera || structuredClone(initialCamera);
  spec.layout.scene.camera.projection = {type:projectionType};
  const style = getComputedStyle(parentElement.host || parentElement);
  spec.layout.paper_bgcolor = style.getPropertyValue('--st-background-color').trim() || 'transparent';
  spec.layout.font = {color: style.getPropertyValue('--st-text-color').trim() || 'inherit'};
  const config = {responsive:true, scrollZoom:true, displaylogo:false,
     modeBarButtonsToRemove:['orbitRotation','tableRotation','pan3d','zoom3d',
       'resetCameraDefault3d','resetCameraLastSave3d']};
  await window.Plotly.react(plot, spec.data, spec.layout, config);
  let currentCamera = structuredClone(plot._fullLayout.scene.camera);
  parentElement.querySelector('.grid-nav-hint').textContent = planView
    ? 'Left drag pan · middle drag pan · wheel zoom'
    : 'Left drag orbit · middle drag pan · wheel zoom';
  const applyCamera = async (camera) => {
    currentCamera = {eye:{x:1.25,y:1.25,z:1.25},center:{x:0,y:0,z:0},up:{x:0,y:0,z:1},...camera,projection:{type:projectionType}};
    await window.Plotly.relayout(plot, {
      'scene.camera.eye':currentCamera.eye,
      'scene.camera.center':currentCamera.center,
      'scene.camera.up':currentCamera.up,
      'scene.camera.projection.type':currentCamera.projection.type});
    saveCamera();
  };
  const saveCamera = (event = {}) => {
    // Native mouse gestures publish their camera in relayout events; the
    // figure's original layout.camera can remain unchanged during a gesture.
    if (event['scene.camera']) currentCamera = structuredClone(event['scene.camera']);
    if (currentCamera) {
      try { sessionStorage.setItem(storageKey, JSON.stringify(currentCamera)); } catch (_) {}
    }
  };
  plot.on('plotly_relayout', saveCamera);
  plot.on('plotly_relayouting', saveCamera);
  const reset = parentElement.querySelector('[data-view="reset"]');
  const top = parentElement.querySelector('[data-view="top"]');
  const front = parentElement.querySelector('[data-view="front"]');
  top.hidden = front.hidden = planView;
  reset.onclick = () => applyCamera({...structuredClone(initialCamera),
    projection:{type:projectionType}});
  top.onclick = () => applyCamera({eye:{x:0,y:0,z:2.2},center:{x:0,y:0,z:0},
    up:{x:0,y:1,z:0},projection:{type:projectionType}});
  front.onclick = () => applyCamera({eye:{x:0,y:-2.2,z:0},center:{x:0,y:0,z:0},
    up:{x:0,y:0,z:1},projection:{type:projectionType}});


  // Plotly's right-drag is pan. Translate middle-button gestures locally to
  // that supported gesture, without changing the left-button orbit mode.
  // Capture outside the canvas too, so releasing outside a viewer ends the pan.
  let middleTarget = null;
  let forwarding = false;
  const forward = (event, type, buttons) => {
    event.preventDefault();
    event.stopImmediatePropagation();
    forwarding = true;
    try {
      middleTarget.dispatchEvent(new MouseEvent(type, {bubbles:true,cancelable:true,
        view:window,clientX:event.clientX,clientY:event.clientY,
        screenX:event.screenX,screenY:event.screenY,button:2,buttons,
        shiftKey:event.shiftKey,ctrlKey:event.ctrlKey,altKey:event.altKey,metaKey:event.metaKey}));
    } finally { forwarding = false; }
  };
  const down = event => {
    if (forwarding || event.button !== 1 || !event.target.closest('.gl-container')) return;
    middleTarget = event.target;
    forward(event, 'mousedown', 2);
  };
  const move = event => {
    if (middleTarget && !forwarding) {
      if (event.buttons & 4) forward(event, 'mousemove', 2);
      else { forward(event, 'mouseup', 0); middleTarget = null; }
    }
  };
  const up = event => {
    if (!middleTarget || forwarding || event.button !== 1) return;
    forward(event, 'mouseup', 0);
    middleTarget = null;
  };
  const context = event => event.preventDefault();
  const wheel = event => {
    // Use one predictable wheel dolly for every viewer, saving it immediately
    // rather than waiting for Plotly's deferred native wheel notifications.
    if (!event.target.closest('.gl-container') || !event.deltaY) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const units = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? plot.clientHeight : 1;
    const factor = Math.exp(Math.max(-.5, Math.min(.5, event.deltaY * units * .002)));
    const camera = structuredClone(currentCamera);
    const direction = ['x','y','z'].map(axis => camera.eye[axis] - camera.center[axis]);
    const radius = Math.hypot(...direction);
    const next = Math.max(.03, Math.min(100, radius * factor));
    ['x','y','z'].forEach((axis,index) => {
      camera.eye[axis] = camera.center[axis] + direction[index] * next / (radius || 1);
    });
    applyCamera(camera);
  };
  plot.addEventListener('mousedown', down, true);
  plot.addEventListener('contextmenu', context);
  plot.addEventListener('wheel', wheel, {capture:true, passive:false});
  document.addEventListener('mousemove', move, true);
  document.addEventListener('mouseup', up, true);
  const resize = new ResizeObserver(() => window.Plotly.Plots.resize(plot));
  resize.observe(parentElement);
  return () => {
    resize.disconnect();
    plot.removeEventListener('mousedown', down, true);
    plot.removeEventListener('contextmenu', context);
    plot.removeEventListener('wheel', wheel, true);
    document.removeEventListener('mousemove', move, true);
    document.removeEventListener('mouseup', up, true);
    reset.onclick = top.onclick = front.onclick = null;
    plot.removeListener('plotly_relayout', saveCamera);
    plot.removeListener('plotly_relayouting', saveCamera);
    window.Plotly.purge(plot);
  };
}
"""
)

_PLOT = st.components.v2.component(
    "go_forward_grid_mesh",
    html="""<div class="grid-navigation" role="group" aria-label="Viewer navigation">
      <button type="button" data-view="reset">Reset camera</button>
      <button type="button" data-view="top">Top</button>
      <button type="button" data-view="front">Front</button>
    </div>
    <div class="grid-plot" role="img" aria-label="Interactive geological 3D viewer"></div>
    <div class="grid-nav-hint"></div>""",
    css="""
    .grid-navigation {display:flex;flex-wrap:wrap;align-items:center;gap:8px;}
    .grid-navigation button {font:inherit;color:var(--st-text-color);background:var(--st-background-color);
      border:1px solid var(--st-border-color);border-radius:4px;padding:4px 10px;cursor:pointer;}
    .grid-navigation [hidden] {display:none;}
    .grid-nav-hint {color:var(--st-text-color);font:inherit;}
    """,
    js=_JS,
    isolate_styles=False,
)


def grid_plot(figure, *, key, revision):
    _PLOT(
        data={"figure": figure.to_json(), "revision": revision, "camera_key": str(key)},
        key=key,
        height=int(figure.layout.height or 700) + 100,
        width="stretch",
    )
