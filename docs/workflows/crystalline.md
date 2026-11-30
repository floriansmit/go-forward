# Crystalline Rocks Workflow

The crystalline rocks profile targets igneous intrusive complexes, metamorphic basements, and hydrothermal fracture/shear zones for deep geothermal and critical mineral exploration.

```mermaid
graph TD
    A["1. Geological Framework<br/>(Pluton, Aureole, Gneiss, Shear Zone)"] --> B["2. Rock Classification<br/>(Integer RockType / Lithology)"]
    B --> C["3. Crystalline Geomechanics<br/>(Intact rock stiffness, friction, energy)"]
    C --> D["4. DFM Fracture Modelling<br/>(Shear activation & hydrothermal jointing)"]
```

---

## 1. Geological Framework & Rock Types

Crystalline environments skip porous sedimentary burial diagenesis entirely. The workflow models rock mechanics and tectonic fracture networks directly across lithological domains:

- **1: Granite Pluton:** Low matrix porosity, high Young's modulus ($E \approx 50 - 70\text{ GPa}$), high tensile strength.
- **2: Contact Metamorphic Aureole:** Thermally altered hornfels/skarn with anisotropic jointing.
- **3: Gneissic Basement Host Rock:** Foliated regional metamorphic host rock.
- **4: Fractured Shear Zone:** Tectonically damaged zone with enhanced permeability and reduced stiffness.

![Crystalline Pluton Model](../assets/images/crystalline_tab1_inspect.png)


---

## 2. Geomechanical Parameter Assignment

In the **FFM Geomech preparation** tab (Tab 2 in the Crystalline rocks profile), mechanical parameters are assigned per integer `RockType` or `Lithology` code using the `crystalline_compact_framework` critical-porosity starting curve together with a selected porosity property (or the optional depth-compaction fallback where porosity is absent):
- Reference Young's Modulus ($E_{\text{ref}}$ in GPa, starting default `60 GPa`).
- Poisson's Ratio ($\nu$, starting default `0.24`).
- Friction Coefficient ($\mu$, starting default `0.65`) and Critical Fracture Energy ($G_c$, starting default `100 J/m²`).
- Cohesion ($C$) and Tensile Strength ($T$) are stored in `geomechanics_config.json` for documentation and future DFM use (the current DFM executable inputs written to GRDECL are `YoungsModulus_Pa`, `PoissonsRatio`, `FrictionCoefficient`, `FractureEnergy_J_m2`, `DFNPorosity`, `DFNEffectiveStress_MPa`, `GeomechSource`, and optional `DIPAZIMUTH`).

**Roadmap:** Direct rock-type-only mechanical assignment without requiring a porosity keyword, crystalline-specific depth/damage laws, and forwarding Cohesion/Tensile inputs to DFM are planned future enhancements.

---

## 3. DFM Generator Execution

The generated `YoungsModulus_Pa`, `PoissonsRatio`, `FrictionCoefficient`, `FractureEnergy_J_m2`, `DFNPorosity`, and `DFNEffectiveStress_MPa` properties are ingested by `DFMGenerator_GRDECL.exe` (via **FFM Run DFM**) to simulate natural fracture networks under regional far-field tectonic stress regimes.
