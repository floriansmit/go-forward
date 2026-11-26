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
export default async function ({data, parentElement, key}) {
  const plot = parentElement.querySelector('.grid-plot');
  const spec = JSON.parse(data.figure);
  const storageKey = 'go-forward-grid-camera:' + key + ':' + data.revision;
  let camera;
  try { camera = JSON.parse(sessionStorage.getItem(storageKey)); } catch (_) {}
  if (camera) spec.layout.scene.camera = camera;
  const style = getComputedStyle(parentElement.host || parentElement);
  spec.layout.paper_bgcolor = style.getPropertyValue('--st-background-color').trim() || 'transparent';
  spec.layout.font = {color: style.getPropertyValue('--st-text-color').trim() || 'inherit'};
  await window.Plotly.react(plot, spec.data, spec.layout,
    {responsive:true, scrollZoom:true, displaylogo:false});
  const saveCamera = () => {
    const current = plot._fullLayout?.scene?.camera;
    if (current) {
      try { sessionStorage.setItem(storageKey, JSON.stringify(current)); } catch (_) {}
    }
  };
  plot.on('plotly_relayout', saveCamera);
  const resize = new ResizeObserver(() => window.Plotly.Plots.resize(plot));
  resize.observe(parentElement);
  return () => {
    resize.disconnect();
    plot.removeListener('plotly_relayout', saveCamera);
    window.Plotly.purge(plot);
  };
}
"""
)

_PLOT = st.components.v2.component(
    "go_forward_grid_mesh",
    html='<div class="grid-plot" role="img" aria-label="Interactive geological grid cells"></div>',
    js=_JS,
    isolate_styles=False,
)


def grid_plot(figure, *, key, revision):
    _PLOT(
        data={"figure": figure.to_json(), "revision": revision},
        key=key,
        height=740,
        width="stretch",
    )
