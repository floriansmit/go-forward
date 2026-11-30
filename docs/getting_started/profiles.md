# Project Profiles & Architecture

GO-Forward organizes input models and output artifacts by project. Each project directory under `data/<project-name>/` contains a `project_config.json` defining its geological profile.

```text
data/
└── <project-name>/
    ├── project_config.json            # Profile selection & metadata
    └── original_grdecl/               # Input GRDECL realization files
        ├── *.grdecl
        └── facies_config.json         # Facies/Rock-type labels and colors
```


---

## The Four Workflow Profiles

| Profile | Folder Suffix | Domain / Use Case | Diagenesis Stage | Downstream FFM / Analysis |
| :--- | :--- | :--- | :--- | :--- |
| **MVP** | `_mvp` | Integrated clastic demonstrator (e.g. Gassum Fm, 5 realizations) | T>Map 3D point set roundtrip (Best-fit, Union, Control, Uber) | Full FFM Geomech preparation, FFM Run DFM, and FFM View results |
| **Siliciclastics** | `_siliciclastics` | Production-oriented clastic T>Map handoff | T>Map 3D point set roundtrip (Best-fit, Union, Control, Uber) | Fault Seal Analysis placeholder (FFM/DFM tabs hidden) |
| **Carbonates** | `_carbonates` | Reef complexes, shoals, carbonate platforms | Scaffolded finite-element mesh & GOLEM/PHREEQC handoff (or direct DionisosFlow properties) | FFM Geomech preparation, FFM Run DFM, and FFM View results |
| **Crystalline rocks** | `_crystalline` | Granite plutons, basement gneisses, shear zones | Skipped (diagenesis not applicable) | Direct `RockType` / `Lithology` geomechanics preparation, FFM Run DFM, and FFM View results |

---

## Project Configuration Format

`project_config.json` records the active rock profile (`"MVP"`, `"Siliciclastics"`, `"Carbonates"`, or `"Crystalline rocks"`):

```json
{
  "project_name": "MVP_Gassum_mvp",
  "workflow_profile": "MVP",
  "workflow_suffix": "mvp"
}
```

When switching projects in the Streamlit dashboard sidebar, the dashboard dynamically adapts the visible tabs:
- For **MVP**, all five integrated stages are visible: **FSM → FDM (GRDECL → 3D points)**, **FDM Append & View**, **FFM Geomech preparation**, **FFM Run DFM**, and **FFM View results**.
- For **Siliciclastics**, **FSM → FDM (GRDECL → 3D points)** and **FDM Append & View** expose the T>Map roundtrip, followed by the **Fault Seal Analysis** placeholder (FFM geomechanics and DFM tabs are hidden).
- For **Carbonates**, **FSM GRDECL → Mesh** and **FDM Carbonate Diagenesis** scaffold finite-element mesh preparation and GOLEM/PHREEQC imports, followed by **FFM Geomech preparation**, **FFM Run DFM**, and **FFM View results**.
- For **Crystalline rocks**, diagenesis tabs are omitted, routing directly from **GRDECL Inspect** to **FFM Geomech preparation**, **FFM Run DFM**, and **FFM View results**.

### MVP & Siliciclastics Profile (Gassum Formation)
![Siliciclastics Profile](../assets/images/siliciclastics_tab1_prepare.png)

### Carbonates Profile (Reef Demo)
![Carbonates Profile](../assets/images/carbonates_tab1_inspect.png)

### Crystalline Profile (Pluton Demo)
![Crystalline Profile](../assets/images/crystalline_tab1_inspect.png)
