"""OpenFOAM conjugate heat-transfer case construction and field sampling."""

from pathlib import Path
import re

import numpy as np

from .mesh import CELL_IDS, RADIUS, centre, foam_header, foam_list, prepare

SOLIDS = ("plate", "tim", *CELL_IDS)
REGIONS = ("fluid", *SOLIDS)


def dictionary(path, contents, foam_type="dictionary"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(foam_header(foam_type, path.name) + contents, encoding="ascii")


def patch_names(case, region):
    boundary = (case / "constant" / region / "polyMesh" / "boundary").read_text()
    return {match[1]: match[2] for match in re.finditer(r"(\w+)\s*\{\s*type\s+(\w+)\s*;", boundary)}


def field(case, region, name, dimensions, initial, conditions, vector=False):
    boundary = "\n".join(f" {key}\n {{\n  {value}\n }}" for key, value in conditions.items())
    dictionary(case / "0" / region / name,
               f"dimensions {dimensions};\ninternalField uniform {initial};\nboundaryField\n{{\n{boundary}\n}}\n",
               "volVectorField" if vector else "volScalarField")


def solid_properties(density, cp, conductivity):
    anisotropic = isinstance(conductivity, tuple)
    transport = "constAnIso" if anisotropic else "constIso"
    expression = ("kappa (" + " ".join(map(str, conductivity)) + ")") if anisotropic else f"kappa {conductivity}"
    coordinate_system = ("coordinateSystem { type cartesian; origin (0 0 0); "
                         "coordinateRotation { type axesRotation; e1 (1 0 0); e2 (0 1 0); } }\n"
                         if anisotropic else "")
    return f"""thermoType
{{
    type heSolidThermo;
    mixture pureMixture;
    transport {transport};
    thermo hConst;
    equationOfState rhoConst;
    specie specie;
    energy sensibleEnthalpy;
}}
mixture
{{
    specie {{ molWeight 20; }}
    equationOfState {{ rho {density}; }}
    thermodynamics {{ Cp {cp}; Hf 0; }}
    transport {{ {expression}; }}
}}
""" + coordinate_system


def fluid_properties(rho, viscosity, cp, conductivity):
    prandtl = viscosity * cp / conductivity
    return f"""thermoType
{{
    type heRhoThermo;
    mixture pureMixture;
    transport const;
    thermo hConst;
    equationOfState rhoConst;
    specie specie;
    energy sensibleEnthalpy;
}}
mixture
{{
    specie {{ molWeight 34; }}
    equationOfState {{ rho {rho}; }}
    thermodynamics {{ Cp {cp}; Hf 0; }}
    transport {{ mu {viscosity}; Pr {prandtl}; }}
}}
"""


def schemes(fluid):
    divergences = (
        "div(phi,U) Gauss upwind; div(phi,h) Gauss upwind;"
        "div(phi,K) Gauss upwind; div(phi,Ekp) Gauss upwind;"
        "div(phiv,p) Gauss upwind;"
        "div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;"
        "div(((muEff)*dev2(T(grad(U))))) Gauss linear;"
    ) if fluid else ""
    return ("ddtSchemes { default Euler; }\n"
            "gradSchemes { default Gauss linear; }\n"
            f"divSchemes {{ default none; {divergences} }}\n"
            "laplacianSchemes { default Gauss linear corrected; }\n"
            "interpolationSchemes { default linear; }\n"
            "snGradSchemes { default corrected; }\n"
            "fluxRequired { default no; p_rgh; }\n")


def solution(fluid, frozen_flow=False, outer=2, relaxation=0.65, correctors=2, momentum=True):
    extra = (
        '"(rho|U|h|K|k|epsilon|omega).*" { solver smoothSolver; smoother symGaussSeidel;'
        ' tolerance 1e-9; relTol 0; maxIter 120; }\n'
        '"p_rgh.*" { solver GAMG; smoother DICGaussSeidel; tolerance 1e-8; relTol 0; maxIter 120; }\n'
    ) if fluid else '"h.*" { solver PCG; preconditioner DIC; tolerance 1e-9; relTol 0; maxIter 150; }\n'
    return ("solvers {\n" + extra + "}\n"
            f"PIMPLE {{ nOuterCorrectors {outer}; nCorrectors {correctors}; nNonOrthogonalCorrectors 0;"
            f" momentumPredictor {'yes' if momentum else 'no'};"
            f" frozenFlow {'true' if frozen_flow else 'false'};"
            " pRefCell 0; pRefValue 100000; }\n"
            f"relaxationFactors {{ equations {{ U {relaxation:.6g}; h 1; }} }}\n")


def table_value(times, values, vector=False):
    items = " ".join(f"({float(t):.10g} ({float(v):.10g} 0 0))" if vector
                     else f"({float(t):.10g} {float(v):.10g})" for t, v in zip(times, values))
    first = f"({float(values[0]):.10g} 0 0)" if vector else f"{float(values[0]):.10g}"
    return f"type uniformFixedValue; uniformValue table ({items}); value uniform {first};"


def heat_options(stamps, heat, cell_set=None):
    content = []
    selector = "selectionMode all;" if not cell_set else f"selectionMode cellSet; cellSet {cell_set};"
    key = "heating" if not cell_set else cell_set
    for index, (start, stop, power) in enumerate(zip(stamps[:-1], stamps[1:], heat)):
        content.append(
            f"{key}{index}\n{{\n type scalarSemiImplicitSource;\n active true;\n"
            " scalarSemiImplicitSourceCoeffs\n {\n"
            f"  timeStart {float(start)+1e-7:.13g}; duration {float(stop-start)-1e-7:.13g};\n"
            f"  {selector} volumeMode absolute; injectionRateSuSp {{ h ({float(power):.10g} 0); }}\n"
            " }\n}\n"
        )
    return "".join(content)


def thermal_case(case, controls, thermal, heat, coolant, *, resolution=8, frozen_flow=False, tab_heat=None):
    case = Path(case)
    info = prepare(case, resolution)
    moments = controls["time"]
    initial = controls["initial"] + 273.15
    delta = controls["step"]
    samples = max(1, round(controls["output_interval"] / delta))
    adaptive = thermal.get("max_fluid_courant")
    if adaptive is None:
        output = f"writeControl timeStep; writeInterval {samples}; adjustTimeStep no;\n"
    else:
        output = (f"writeControl adjustableRunTime; writeInterval {controls['output_interval']:.10g};\n"
                  f"adjustTimeStep yes; maxCo {float(adaptive):.8g}; maxDi 1e5; maxDeltaT {delta:.10g};\n")
    dictionary(case / "system" / "controlDict",
               "application chtMultiRegionFoam;\nstartFrom startTime; startTime 0; stopAt endTime;\n"
               f"endTime {float(moments[-1]):.10g}; deltaT {delta:.10g};\n"
               + output + "writeFormat ascii; writePrecision 10;\n"
               "timeFormat general; timePrecision 9; runTimeModifiable no;\n")
    outer = max(1, min(20, int(thermal.get("thermal_outer_correctors", 2))))
    relax = float(thermal.get("momentum_relaxation", 0.65))
    correctors = int(thermal.get("pressure_correctors", 2))
    momentum = bool(thermal.get("momentum_predictor", True))
    dictionary(case / "system" / "fvSolution", solution(True, frozen_flow, outer, relax, correctors, momentum))
    dictionary(case / "constant" / "g", "dimensions [0 1 -2 0 0 0 0];\nvalue (0 0 0);\n",
               "uniformDimensionedVectorField")
    # The full contact model represents local interface resistance as a thin
    # equivalent layer. The layer belongs to both sides of the mapped interface.
    contact = thermal["contact_m2KW"]
    liquid_speed = np.asarray(controls["flow"]) / (60000 * info["inlet_area_m2"])
    liquid_temp = np.asarray(controls["inlet"]) + 273.15
    velocity_initial = f"({liquid_speed[0]:.10g} 0 0)" if frozen_flow else "(0 0 0)"
    rho, viscosity, cp_fluid, k_fluid = coolant
    for name in REGIONS:
        patches = patch_names(case, name)
        fluid = name == "fluid"
        conductivity = (thermal["k_radial_WmK"], thermal["k_radial_WmK"], thermal["k_axial_WmK"])
        if thermal.get("isotropic"):
            conductivity = thermal["k_radial_WmK"]
        if fluid:
            thermo = fluid_properties(rho, viscosity, cp_fluid, k_fluid)
        elif name == "plate":
            thermo = solid_properties(2700, 897, 167)
        elif name == "tim":
            thermo = solid_properties(2200, 1050, thermal["tim_k_WmK"])
        else:
            volume = sum(cell[3] for cell in info["centres_and_volumes"][name])
            thermo = solid_properties(0.068 / volume, thermal["cp_JkgK"], conductivity)
            options = heat_options(moments, heat[name])
            if tab_heat is not None:
                top = max(cell[2] for cell in info["centres_and_volumes"][name])
                tab = [str(i) for i, cell in enumerate(info["centres_and_volumes"][name]) if cell[2] >= top - 0.008]
                sets = case / "constant" / name / "polyMesh" / "sets"
                sets.mkdir(exist_ok=True)
                foam_list(sets / "upperTab", "cellSet", tab)
                options += heat_options(moments, tab_heat[name], "upperTab")
            dictionary(case / "constant" / name / "fvOptions", options)
        dictionary(case / "constant" / name / "thermophysicalProperties", thermo)
        dictionary(case / "constant" / name / "radiationProperties", "radiationModel none;\n")
        dictionary(case / "system" / name / "fvSchemes", schemes(fluid))
        dictionary(case / "system" / name / "fvSolution",
                   solution(fluid, frozen_flow, relaxation=relax, correctors=correctors, momentum=momentum))
        temperature = {}
        for patch, patch_type in patches.items():
            if patch_type == "mappedWall":
                record = ("type compressible::turbulentTemperatureCoupledBaffleMixed; Tnbr T;"
                          f" kappaMethod {'fluidThermo' if fluid else 'solidThermo'}; value uniform {initial};")
                cell_id = name if name in CELL_IDS else patch.split("_to_")[-1]
                if cell_id in CELL_IDS and (name == "tim" or patch.endswith("_to_tim")):
                    resistance = contact.get(cell_id, contact["base"])
                    if resistance > 0:
                        record += f" thicknessLayers ({resistance/2:.10g}); kappaLayers (1);"
                if not thermal.get("coupled_interface", True) and {name, patch.split("_to_")[-1]} == {"plate", "fluid"}:
                    record = "type zeroGradient;"
            elif patch == "inlet":
                record = table_value(moments, liquid_temp)
            elif patch == "ambient" and not fluid and thermal["ambient_h_Wm2K"] > 0:
                record = ("type externalWallHeatFluxTemperature; mode coefficient;"
                          f" Ta constant {controls['ambient'][0] + 273.15}; h uniform {thermal['ambient_h_Wm2K']};"
                          f" kappaMethod solidThermo; value uniform {initial};")
            else:
                record = "type zeroGradient;"
            temperature[patch] = record
        interior = liquid_temp[0] if fluid else initial
        field(case, name, "T", "[0 0 0 1 0 0 0]", interior, temperature)
        field(case, name, "p", "[1 -1 -2 0 0 0 0]", 100000,
              {patch: "type calculated; value uniform 100000;" for patch in patches})
        if fluid:
            dictionary(case / "constant" / name / "turbulenceProperties", "simulationType laminar;\n")
            dictionary(case / "constant" / name / "g", "dimensions [0 1 -2 0 0 0 0];\nvalue (0 0 0);\n",
                       "uniformDimensionedVectorField")
            velocity = {patch: "type noSlip;" for patch in patches}
            velocity["inlet"] = table_value(moments, liquid_speed, vector=True)
            velocity["outlet"] = "type pressureInletOutletVelocity; value uniform (0 0 0);"
            field(case, name, "U", "[0 1 -1 0 0 0 0]", velocity_initial, velocity, vector=True)
            hydro = {patch: "type fixedFluxPressure; value uniform 100000;" for patch in patches}
            hydro["outlet"] = "type fixedValue; value uniform 100000;"
            field(case, name, "p_rgh", "[1 -1 -2 0 0 0 0]", 100000, hydro)
    return info


def read_field(path, what="internalField"):
    text = path.read_text(encoding="ascii")
    if what != "internalField":
        patch = re.search(r"\b" + re.escape(what) + r"\s*\{([^{}]*)\}", text)
        if patch is None:
            raise ValueError(f"No {what} in {path}")
        text = patch[1]
        what = "value"
    scalar = re.search(r"\b" + what + r"\s+uniform\s+([-+.0-9eE]+)\s*;", text)
    if scalar:
        return np.array([float(scalar[1])])
    values = re.search(r"\b" + what + r"\s+nonuniform\s+List<scalar>\s+\d+\s*\(([^)]*)\)", text)
    if values is None:
        raise ValueError(f"No scalar field in {path}")
    return np.fromstring(values[1], sep=" ")


def regional_means(info, case, stamp):
    means, cores, skins = {}, {}, {}
    for name in REGIONS:
        directory = case / str(stamp) / name
        points = np.asarray(info["centres_and_volumes"][name])
        weights = points[:, 3]
        values = read_field(directory / "T") - 273.15
        values = np.broadcast_to(values, (len(points),))
        means[name] = float(np.average(values, weights=weights))
        if name in CELL_IDS:
            x, y, z = centre(name)
            radial = np.hypot(points[:, 0] - x, points[:, 1] - y)
            axial = abs(points[:, 2] - z) <= 0.025
            core = (radial <= RADIUS * 0.52) & axial
            skin = (radial >= RADIUS * 0.68) & axial
            cores[name] = float(np.average(values[core], weights=weights[core]))
            skins[name] = float(np.average(values[skin], weights=weights[skin]))
    return means, cores, skins
