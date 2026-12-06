# Badlands Studio for Windows x64

Extract the entire portable folder and open **Badlands Studio.cmd**. A Windows executable launcher is also included. The application includes Python, Qt, Qt WebEngine, PyVista and VTK. The model setup and risk tabs run the shared Badlands interface inside the window. The 3D results tab is a native PyVista renderer.

**Open project folder** selects the project that contains `FSM pyBadlands` and `original_grdecl`. A new empty project can also be used. The managed Badlands solver uses WSL2. Its initial installation is initiated from the model setup screen. Advanced solver settings allow an existing Badlands WSL distribution or Python environment.

After exporting a simulation, select **Open grid in PyVista**. **Open GRDECL** also reads a previously exported grid. Keep the companion `.badlands.json` next to the grid for property selection. Use the I and J controls to position cross sections or a fence, and vertical scale to inspect thin layers. The project facies dictionary supplies model colours.

In **Open result comparison → Well logs**, select the observed curve and **Environmental facies**. **Observed facies dictionary** offers the Stenlille detailed and Regional Petrel templates. Published FA identifiers connect the LAS dictionary to the project model dictionary. Check the displayed equivalents, especially for regional groups. The matched observations CSV preserves the source LAS and model codes.

To rebuild from a Windows x64 checkout, install uv and its managed Python 3.12 and run:

```powershell
pwsh -File packaging/build_badlands_windows.ps1 -Destination dist/Badlands-Studio-x64
```

Choose a fresh destination. The executable starts the bundled runtime relative to its own directory. Qt and PyVista render locally. Simulations and ensembles write to the chosen project.
