# Carbonates Workflow

The carbonates profile addresses complex biogenic reef frameworks, platform grainstones, and lagoonal wackestone-mudstone successions.

```mermaid
graph TD
    A["1. Carbonate FSM<br/>(Reef crest, flank, lagoon, basinal marl)"] --> B["2. Reactive Diagenesis / Mineralogy<br/>(DionisosFlow direct / PHREEQC / GOLEM)"]
    B --> C["3. Carbonate Geomechanics<br/>(Calcite/dolomite stiffness, boundstone strength)"]
    C --> D["4. DFM Fracture Modelling<br/>(Joint set development in brittle facies)"]
```

---

## 1. Carbonate Facies & Grid Models

Carbonate models typically exhibit pronounced spatial heterogeneity, steep reef margin geometries, and early cementation:

- **1: Reef Crest Framework Boundstone:** Rigid skeletal framework with high primary permeability.
- **2: Reef Flank Grainstone-Packstone:** High-energy skeletal debris with moderate-to-high porosity.
- **3: Back-Reef Lagoonal Wackestone:** Low-energy muddy carbonates.
- **4: Fore-Reef Slope Packstone:** Slump and breccia deposits.
- **5: Basinal Mudstone-Marl:** Deep-water low-permeability marls.

Demonstration grids can be generated with:
```powershell
uv run python scripts/create_demo_grdecl_projects.py
```

![Carbonate Reef Model](../assets/images/carbonates_tab1_inspect.png)


---

## 2. Diagenetic Handoffs & Mineralogy

Unlike siliciclastic systems where quartz cementation dominates burial diagenesis, carbonate diagenesis includes:
- Early marine cementation and micritization.
- Meteoric dissolution and karstification.
- Dolomitization and burial recrystallization.

In the GO-Forward workflow, mineralogical volumes (calcite, dolomite, anhydrite, clay) and porosity fields can be:
1. **Directly Imported:** Sourced from DionisosFlow multi-mineral outputs.
2. **Reactive Diagenesis Handoff:** Prepared for finite-element geochemical simulators (e.g. PHREEQC, GOLEM) and re-appended to the authoritative GRDECL.

---

## 3. Geomechanical Calibration & Fracture Modeling

In the current implementation, **FFM Geomech preparation** uses the `carbonate_chalk_critical_porosity` critical-porosity baseline formula (default $\phi_c = 0.40$, $E_{\text{ref}} = 45\text{ GPa}$, with an optional mineral/cement multiplier) so facies-level starting values can be configured and calibrated per carbonate facies.

**Roadmap:** Explicit mineral-mixing elastic moduli (e.g. calcite $E_{\text{calcite}} \approx 70 - 80\text{ GPa}$ and dolomite $E_{\text{dolomite}} \approx 90 - 110\text{ GPa}$), lithology-specific critical porosity envelopes (such as higher $\phi_c$ for chalks), and a dedicated GOLEM/PHREEQC schema + CellIndex re-append pipeline are planned future extensions. Brittle reef crest and flank grainstones are predisposed to earlier jointing compared to ductile basinal marls.
