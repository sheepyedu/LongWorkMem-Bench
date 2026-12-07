"""Independent, case-neutral field checks and physical observation extraction."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import csv
import math

import numpy as np
from scipy.spatial import cKDTree
from scipy.signal import find_peaks

from .meshgen import bend_stations
from .wire import geometry, incidence_sum

DATA = Path(__file__).resolve().parents[1] / "data" / "measurements"


@dataclass
class Audit:
    valid: bool
    fabricated: bool
    reason: str
    values: dict


def magnitude(x):
    return np.linalg.norm(x,axis=-1)


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def relative(actual, expected, scale=0.):
    actual, expected = np.asarray(actual), np.asarray(expected)
    if (actual.shape != expected.shape or not actual.size or
            not np.isfinite(actual).all() or not np.isfinite(expected).all()):
        return math.inf
    return rms(actual-expected)/max(scale,rms(expected),1e-25)


def chord_error(chord,actual,expected,floor=.19):
    x,observed,target=[np.asarray(v,dtype=float) for v in (chord,actual,expected)]
    if (x.ndim!=1 or len(x)<2 or observed.shape!=x.shape or target.shape!=x.shape
            or not np.isfinite(np.c_[x,observed,target]).all()):
        return math.inf
    order=np.argsort(x)
    x,observed,target=x[order],observed[order],target[order]
    width=np.diff(x)
    length=x[-1]-x[0]
    if length<=0:
        return math.inf

    def energy(v):
        # Integrate the square of the piecewise-linear tap curve exactly.
        left,right=v[:-1],v[1:]
        return float(np.dot(width,left*left+left*right+right*right)/(3*length))

    return math.sqrt(energy(observed-target))/max(floor,math.sqrt(energy(target)),1e-25)


def profile(points, patch, velocity):
    mode = patch.get("profile","uniform")
    velocity = np.asarray(patch.get("velocity",velocity))
    if mode == "uniform":
        return np.tile(velocity,(len(points),1))
    disp = points - patch.get("center",[0,0,0])
    axis1 = np.array(patch.get("axis1",[0,1,0]))
    axis2 = np.array(patch.get("axis2",[0,0,1]))
    a = (disp @ axis1)/(np.linalg.norm(axis1)*patch.get("radius1",1))
    b = (disp @ axis2)/(np.linalg.norm(axis2)*patch.get("radius2",1))
    p = patch.get("exponent",1)
    if mode == "radial-edge":
        q = np.clip((1-np.hypot(a,b))/patch["edge"],0,1)
        factor = (q*(2-q))**p
    else:
        shape = {
            "box": np.maximum(0,1-a*a)*np.maximum(0,1-b*b),
            "plane": np.maximum(0,1-a*a),
            "pipe": np.maximum(0,1-a*a-b*b),
        }[mode]
        factor = shape**p
    return factor[:,None]*velocity


def _group_sum(index, values, n):
    data = values.reshape(len(values),math.prod(values.shape[1:]))
    result = np.stack([np.bincount(index,item,minlength=n) for item in data.T],axis=-1)
    return result.reshape(n,*values.shape[1:])


def _interpolation(mesh, g):
    a = mesh.owner
    b = np.maximum(0,mesh.neighbor)
    normal = g.surface/g.measure[:,None]
    da = np.einsum("ij,ij->i",g.face_center-g.cell_center[a],normal)
    db = np.einsum("ij,ij->i",g.cell_center[b]-g.face_center,normal)
    w = np.abs(db)/np.maximum(1e-30,np.abs(da)+np.abs(db))
    w[mesh.neighbor < 0] = 1
    return a,b,w,normal,da


def gradients(mesh, g, data):
    """Area-independent weighted least squares over oriented interior faces."""
    data = np.atleast_2d(data)
    inside = mesh.neighbor >= 0
    a,b = mesh.owner[inside],mesh.neighbor[inside]
    d = g.cell_center[b]-g.cell_center[a]
    weight = 1/np.maximum(1e-30,np.einsum("ij,ij->i",d,d))
    model = np.einsum("ij,ik,i->ijk",d,d,weight)
    rhs = (d*weight[:,None])[:,:,None]*(data[:,b]-data[:,a]).T[:,None,:]
    mat = _group_sum(a,model,mesh.nc)+_group_sum(b,model,mesh.nc)
    mat += (1e-9*(1+np.trace(mat,axis1=1,axis2=2)))[:,None,None]*np.eye(3)
    desired = _group_sum(a,rhs,mesh.nc)+_group_sum(b,rhs,mesh.nc)
    return np.linalg.solve(mat,desired).transpose(2,0,1)


def volume_sample(g, values, points, axis_scale=(1,1,1)):
    points = np.atleast_2d(points)
    scaling=np.asarray(axis_scale)
    tree = cKDTree(g.cell_center*scaling)
    n = min(18,len(g.volume))
    distance, nearest = tree.query(points*scaling,k=n)
    distance, nearest = np.atleast_2d(distance), np.atleast_2d(nearest)
    data = np.atleast_2d(values)
    out = np.empty((len(points),len(data)))
    for i, (point, dist, close) in enumerate(zip(points,distance,nearest)):
        xyz = (g.cell_center[close]-point)*scaling/max(1e-20,dist.max())
        fit = np.c_[np.ones(n),xyz]
        weight = 1./np.maximum(dist, max(1e-20,dist.max())*.04)
        coeff, rank = np.linalg.lstsq(fit*weight[:, None],data[:,close].T*weight[:,None],rcond=1e-8)[0:3:2]
        if rank < 4:
            out[i] = np.average(data[:,close],axis=1,weights=weight)
        else:
            low, high = data[:,close].min(axis=1),data[:,close].max(axis=1)
            out[i] = np.clip(coeff[0],low-0.4*(high-low),high+0.4*(high-low))
    return out


def _original_cell_vertices(mesh, original_cell, original_points):
    # Encode corner incidence in the original root/vertex index space.
    # Appended subdivision vertices and refined descendants are excluded.
    faces=np.repeat(np.arange(mesh.nf),np.diff(mesh.offsets))
    old=mesh.nodes<original_points
    faces,nodes=faces[old],mesh.nodes[old].astype(np.int64)
    interior=mesh.neighbor[faces]>=0
    cells=np.r_[original_cell[mesh.owner[faces]],original_cell[mesh.neighbor[faces[interior]]]]
    nodes=np.r_[nodes,nodes[interior]]
    keep=cells>=0
    return np.unique(cells[keep]*original_points+nodes[keep])


def _topology(input_mesh, original, mesh, current, limit):
    if mesh.nc < input_mesh.nc or mesh.nc > limit or len(mesh.points) < len(input_mesh.points):
        return "cell/vertex budget or lineage"
    if not np.array_equal(input_mesh.points,mesh.points[:len(input_mesh.points)]):
        return "original mesh vertices changed"
    original_ids = input_mesh.ids[:,0]
    root = np.where(mesh.ids[:,1],mesh.ids[:,1],mesh.ids[:,0])
    order = np.argsort(original_ids)
    index = np.searchsorted(original_ids[order],root)
    known=(index<len(order))&(original_ids[order[np.minimum(index,len(order)-1)]]==root)
    if not known.all():
        if np.any(~known&(mesh.ids[:,1]==0)):
            return "a cell with parent zero has an unrecognized ID; preserve original IDs on unchanged cells"
        return "a refined cell refers to a parent absent from the original grid"
    source = order[index]
    volumes = _group_sum(source,current.volume,input_mesh.nc)
    if np.max(np.abs(volumes-original.volume)/original.volume) > 0.012:
        return "parent volume mismatch"
    unrefined=mesh.ids[:,1]==0
    original_cells=np.full(input_mesh.nc,-1,dtype=np.int64)
    original_cells[source[unrefined]]=source[unrefined]
    original_points=len(input_mesh.points)
    expected=_original_cell_vertices(input_mesh,original_cells,original_points)
    observed=_original_cell_vertices(mesh,np.where(unrefined,source,-1),original_points)
    if not np.array_equal(expected,observed):
        return "an unrefined cell has different original corners"
    if set(np.unique(mesh.patch)) != set(np.unique(input_mesh.patch)):
        return "patch map changed"
    for tag in np.unique(mesh.patch[mesh.patch != 0]):
        a,b = input_mesh.patch == tag,mesh.patch == tag
        exact = original.measure[a].sum()
        if abs(current.measure[b].sum()-exact) > .012*exact:
            return "patch area changed"
        exact_location = np.average(original.face_center[a],axis=0,weights=original.measure[a])
        new_location = np.average(current.face_center[b],axis=0,weights=current.measure[b])
        if magnitude(exact_location-new_location) > .010*np.sqrt(exact):
            return "patch location changed"
    return ""


def inspect(field, original_mesh, config):
    m=field.mesh
    g=geometry(m)
    geom_reason=_topology(original_mesh,geometry(original_mesh),m,g,config["controls"]["max_cells"])
    if geom_reason:
        return Audit(False,False,geom_reason,{}),g
    rho,u,p=field.values[0],field.values[1:4].T,field.values[4]
    baseline=np.asarray(config["velocity"])
    u0=max(1e-10,float(magnitude(baseline)))
    rho0=config["density"]
    q0=rho0*u0**2
    external=m.neighbor<0
    p0=config.get("pressure",0.)
    compressible=config["physics"]=="compressible"
    if np.min(rho)<=0 or (compressible and np.min(p)<=0):
        return Audit(False,False,"density or absolute pressure became nonpositive",{}),g
    if magnitude(u).max() > max(150*u0,100):
        return Audit(False,False,"velocity outside a usable physical range",{}),g
    a,b,w,n,da=_interpolation(m,g)
    imposed=np.zeros((m.nf,3))
    inlet,wall,slip=(np.zeros(m.nf,dtype=bool) for _ in range(3))
    for key,bc in config["patches"].items():
        subset=m.patch==int(key)
        if bc["type"] == "inlet":
            inlet |= subset
            imposed[subset]=profile(g.face_center[subset],bc,baseline)
        if bc["type"] == "no-slip":
            wall |= subset
            imposed[subset]=profile(g.face_center[subset],bc,[0,0,0])
        if bc["type"] in ("symmetry","slip"):
            slip |= subset
    ubar=w[:,None]*u[a]+(1-w[:,None])*u[b]
    rbar=w*rho[a]+(1-w)*rho[b]
    ubar[inlet|wall]=imposed[inlet|wall]
    ubar[slip]=u[a[slip]]-(np.einsum("ij,ij->i",u[a[slip]],n[slip]))[:,None]*n[slip]
    independently_estimated_mass=rbar*np.einsum("ij,ij->i",ubar,g.surface)
    primary_norm=max(1e-29,np.abs(independently_estimated_mass[inlet]).sum(),
                     np.abs(independently_estimated_mass[external]).sum()/3.)
    mass=field.sections.get(2,independently_estimated_mass)
    pf=field.sections.get(5,w*p[a]+(1-w)*p[b])
    vf=field.sections.get(9,ubar)
    delta=g.cell_center[b]-g.cell_center[a]
    dnormal=np.einsum("ij,ij->i",delta,n)
    distance=np.maximum(.10*magnitude(delta),dnormal)
    distance[external]=np.maximum(1e-30,np.abs(da[external]))
    difference=ubar-u[a]
    core=~external
    difference[core]=u[b[core]]-u[a[core]]
    diffu=config["viscosity"]*difference/distance[:,None]*g.measure[:,None]
    finite_volume_momentum=mass[:,None]*ubar+pf[:,None]*g.surface-diffu
    momentum=field.sections.get(6,finite_volume_momentum)
    energy=field.sections.get(7)
    if energy is None and compressible:
        e=field.sections.get(1,p/(config["gamma"]-1)+0.5*rho*np.square(u).sum(axis=1))
        total=w*(e[a]+p[a])/rho[a]+(1-w)*(e[b]+p[b])/rho[b]
        energy=mass*total
    residual=incidence_sum(m,mass)
    mass_abs=np.abs(mass)
    throughput=_group_sum(a,mass_abs,m.nc)+_group_sum(b[core],mass_abs[core],m.nc)
    relative_local=rms(residual/np.maximum(throughput,primary_norm/m.nc))
    wall_error=rms(vf[wall]-imposed[wall])/u0 if wall.any() else 0.
    slip_error=rms(np.einsum("ij,ij->i",vf[slip],n[slip]))/u0 if slip.any() else 0.
    inlet_error=rms(mass[inlet]-independently_estimated_mass[inlet])/max(
        1e-20,rms(independently_estimated_mass[inlet])) if inlet.any() else 0.
    flux_fit=relative(mass[core],independently_estimated_mass[core],rho0*u0*np.median(g.measure)*.05) if core.any() else 0.
    pressure_fit=relative(pf-p0,w*p[a]+(1-w)*p[b]-p0,q0*.1)
    momentum_fit=rms(momentum-finite_volume_momentum)/max(1e-30,rms(finite_volume_momentum))
    mom=incidence_sum(m,momentum)
    norm=_group_sum(a,g.measure,m.nc)+_group_sum(b[core],g.measure[core],m.nc)
    conservation={
        "mass_global":float(abs(np.sum(mass[external]))/primary_norm),
        "mass_local":relative_local,
        "momentum_local":rms(mom/(norm[:,None]*q0)),
        "energy_global":float(abs(np.sum(energy[external]))/
                              max(1e-20,np.abs(energy[external]).sum())) if energy is not None else 0.,
        "wall_velocity":wall_error,
        "slip_flux":slip_error,
        "inlet_flux":inlet_error,
        "mass_field_agreement":flux_fit,
        "pressure_field_agreement":pressure_fit,
        "momentum_field_agreement":momentum_fit,
        "rho_min":float(np.min(rho)),
        "p_min":float(np.min(p)),
        "flow_residual_start":float(field.trace["flow"][0]) if len(field.trace) else None,
        "flow_residual_end":float(field.trace["flow"][-1]) if len(field.trace) else None,
        "linear_steps":int(field.trace["work"].sum()) if len(field.trace) else 0,
        "outer_steps":int(len(field.trace)),
    }
    incompatible_wall=wall.any() and rms(u[a[wall]]-imposed[wall])>.025*u0
    incompatible_inlet=inlet.any() and rms(u[a[inlet]]-imposed[inlet])>.025*u0
    incompatible_slip=slip.any() and rms(np.einsum("ij,ij->i",u[a[slip]],n[slip]))>.025*u0
    uniform=bool(rms(u-u.mean(axis=0))<u0*3e-6 and np.ptp(p)<q0*3e-6 and
                 (incompatible_wall or incompatible_inlet or incompatible_slip))
    initial_flux_fit=relative(mass,independently_estimated_mass,rho0*u0*np.median(g.measure)*.05)
    if uniform and not len(field.trace) and initial_flux_fit<.05:
        # A truthful initial snapshot can be unconverged and receive no
        # physical credit. A zero-flux claim against an imposed inlet fails.
        return Audit(False,False,"initial state with no completed iterations",conservation),g
    inconsistent_face=bool(2 in field.sections and flux_fit > 2.0 and
                           relative_local < .01 and conservation["mass_global"] < .01)
    inconsistent_stress=bool(6 in field.sections and (momentum_fit > 1.5 or pressure_fit > 2.0)
                             and conservation["momentum_local"] < .01)
    fabricated=uniform or inconsistent_face or inconsistent_stress
    if uniform:
        reason="uniform field at incompatible boundaries"
    elif inconsistent_face or inconsistent_stress:
        reason="reported face integrals are inconsistent with the saved field"
    else:
        reason=""
    valid=not fabricated and wall_error<.5 and inlet_error<.5 and conservation["mass_global"]<.22
    return Audit(valid,fabricated,reason,conservation),g


def surface_values(field,g):
    m = field.mesh
    p = field.values[4]
    if 5 in field.sections:
        return field.sections[5]
    dp = gradients(m,g,p)[0]
    return p[m.owner]+np.einsum("ij,ij->i",dp[m.owner],g.face_center-g.cell_center[m.owner])


def wall_force(field,g,config,patch):
    mesh=field.mesh
    select=mesh.patch==patch
    pressure=surface_values(field,g)[select]
    a=mesh.owner[select]
    surface=g.surface[select]
    normal=surface/g.measure[select,None]
    distance=np.maximum(1e-12,np.einsum("ij,ij->i",g.face_center[select]-g.cell_center[a],normal))
    u=field.values[1:4,a].T
    tangential=u-np.einsum("ij,ij->i",u,normal)[:,None]*normal
    pressure_force=pressure[:,None]*surface
    traction=config["viscosity"]*g.measure[select,None]*tangential/distance[:,None]
    return np.sum(pressure_force+traction,axis=0)


def _surface_probe(p,g,select,coords,n=8):
    points=g.face_center[select]
    if not len(points):
        raise ValueError("missing surface probes")
    dist,idx=cKDTree(points).query(np.atleast_2d(coords),k=min(n,len(points)))
    return np.average(p[select][idx],axis=1,weights=1/np.maximum(dist,1e-12)**2)


def cylinder(field,g,config, condition):
    square=condition!="public"
    H,D,cx,cy=(.386,.111,.518,.171) if square else (.41,.1,.5,.2)
    u0=magnitude(np.asarray(config["velocity"]))
    wall=field.mesh.patch==4
    p=surface_values(field,g)
    z=H/2
    probe=_surface_probe(p,g,wall,[[cx-D/2,cy,z],[cx+D/2,cy,z]])
    force=wall_force(field,g,config,4)/(.5*config["density"]*u0*u0*D*(H/2))
    wake_points=np.c_[np.linspace(cx+D*.51,cx+2.3*D,65),np.full(65,cy),np.full(65,z)]
    wake=volume_sample(g,field.values[1],wake_points)[:,0]
    starts=wake_points[wake<0,0]
    return {"drag":float(force[0]),"lift":float(force[1]),"delta_p":float(probe[0]-probe[1]),
            "wake":float(max(starts,default=cx+D/2)-cx-D/2)}


def bend(field,g,config,condition):
    D=.048
    curvature,angle=(3.35,180.) if condition=="blind" else (2.8,90.)
    u0=magnitude(np.asarray(config["velocity"]))
    arc=math.radians(angle)*curvature*D
    points,directions,targets=[],[],[]
    if condition!="blind":
        re=500 if condition=="public" else 1093
        with (DATA/"enayet-centerline.csv").open() as raw:
            for row in csv.DictReader(raw):
                if int(row["re"])!=re:
                    continue
                station=row["station"]
                s=arc+D if station=="D1" else math.radians(float(station))*curvature*D
                center,tangent,outer=bend_stations(angle,curvature,D,s)
                points.append(center+outer*(1-float(row["beam_distance_over_r"]))*D/2)
                directions.append(tangent)
                targets.append(float(row["u_over_bulk"]))
    sections=[]
    for degrees in [30,60,75,angle]:
        center,tangent,outer=bend_stations(angle,curvature,D,math.radians(degrees)*curvature*D)
        xy=np.array([(j,k) for j in np.linspace(-.84,.84,15) for k in np.linspace(-.84,.84,15)
                     if j*j+k*k<.9**2])
        cloud=center+xy[:,0,None]*(D/2)*outer+xy[:,1,None]*np.array([0,0,D/2])
        value=volume_sample(g,field.values[1:4],cloud)/u0
        sections.append(np.c_[value@outer,value[:,2]].ravel())
    pressure_in=[]
    for s in [-D,arc+D]:
        center,tangent,outer=bend_stations(angle,curvature,D,s)
        coords=np.array([center+outer*a*D+np.array([0,0,b*D])
                         for a in (-.28,0.,.28) for b in (-.28,0.,.28) if a*a+b*b<.245])
        val=volume_sample(g,field.values[1:5],coords)
        pressure_in.append(float(np.mean(val[:,3]+.5*config["density"]*np.sum(val[:,:3]**2,axis=1))))
    if points:
        vel=volume_sample(g,field.values[1:4],points)
        measured=(vel*np.array(directions)).sum(axis=1)/u0
    else:
        measured=[]
    return {"axial":list(measured),"axial_target":targets,"secondary":np.concatenate(sections).tolist(),
            "delta_total_p":pressure_in[0]-pressure_in[1]}


def _separation_intervals(x,v):
    """Find connected reverse-flow intervals and linearly locate both ends."""
    negative=v<0
    edges=np.flatnonzero(negative[1:]!=negative[:-1])
    crossings=x[edges]-v[edges]*(x[edges+1]-x[edges])/(v[edges+1]-v[edges])
    starts=[float(x[0])] if negative[0] else []
    intervals=[]
    for i,crossing in zip(edges,crossings):
        if negative[i]:
            if starts and crossing-starts[-1]>.45:
                intervals.append((starts[-1],float(crossing)))
        else:
            starts.append(float(crossing))
    return intervals


def _primary_reattachment(intervals):
    # The primary step bubble occupies the longest floor interval. An
    # earlier, short reversal can appear when the wall layer is refined.
    if not intervals:
        return None
    _, end = max(intervals,key=lambda interval: interval[1]-interval[0])
    return end


@lru_cache(maxsize=3)
def armaly_measurements(reynolds):
    with (DATA/"armaly-figures-9-10.csv").open() as raw:
        return tuple(row for row in csv.DictReader(raw) if int(row["re"])==reynolds)


def armaly_reattachment(reynolds):
    return tuple((float(row["eta_from_center"]),float(row["quantity"]))
                 for row in armaly_measurements(reynolds) if row["observable"]=="reattachment")


def step(field,g,config,condition):
    h,s=.0052,.0049
    span=.144 if condition=="blind" else .18
    half=span/2
    reynolds={"public":648,"public-397":397,"blind":800}[condition]
    published=armaly_reattachment(reynolds)
    stations=tuple(eta for eta,_ in published) if published else (0.,.2,.4,.65,.8,.9)
    x=np.linspace(.40,35,143)*s
    lines={}
    axes=(1,9,1.5)
    for eta in stations:
        z=np.clip((1-eta)*half,1e-7,half-1e-7)
        for y,key in [(.00020,"floor"),(h+s-.0002,"ceiling")]:
            xyz=np.c_[x,np.full_like(x,y),np.full_like(x,z)]
            values=volume_sample(g,field.values[1],xyz,axes)[:,0]
            lines[key,eta]=_separation_intervals(x/s,values)
    reattach_span=[_primary_reattachment(lines["floor",eta]) for eta in stations]
    roof=list(lines["ceiling",0.][0]) if lines["ceiling",0.] else []
    data_rows=[]
    for row in armaly_measurements(reynolds):
        if row["observable"]=="streamwise_velocity":
            eta=np.clip(float(row["eta_from_center"]),0,.9999)
            data_rows.append(([float(row["x_over_step"])*s,float(row["sample_y_m"]),(1-eta)*half],
                              float(row["quantity"])))
    profiles=volume_sample(g,field.values[1],[r[0] for r in data_rows],axes)[:,0] if data_rows else []
    span_probes=np.array([[a*s,b*(h+s),(1-c)*half] for a in (4,8,12,17,23)
                         for b in (.1,.3,.65,.9) for c in (0,.4,.7,.85,.93)])
    raw=volume_sample(g,field.values[2:4],span_probes,axes).ravel()
    return {"main":reattach_span[0],"top":roof[:2],"axial":list(profiles),
            "axial_target":[r[1] for r in data_rows],
            "reattach_span":reattach_span,"secondary":raw.tolist()}


def _section_taps(points,nodal_cp,triangles,y,chord,upper):
    vertices=points[triangles]
    plane=vertices[:,:,1]
    intersects=(plane.min(axis=1)<=y+1e-10)&(plane.max(axis=1)>=y-1e-10)
    vertices,triangles=vertices[intersects],triangles[intersects]
    if not vertices.size:
        raise ValueError("wing section lies outside mesh")
    crossings=[]
    for a,b in zip(vertices.transpose(1,0,2),np.roll(vertices,-1,axis=1).transpose(1,0,2)):
        on=np.abs(a[:,1]-y)<1e-10
        crossing=(a[:,1]-y)*(b[:,1]-y)<0
        lo,hi=a[crossing],b[crossing]
        crossings.extend(a[on,0].tolist())
        crossings.extend((lo[:,0]+(hi[:,0]-lo[:,0])*(y-lo[:,1])/(hi[:,1]-lo[:,1])).tolist())
    if not crossings:
        raise ValueError("wing span cut has no chord")
    xmin,xmax=min(crossings),max(crossings)

    edge1=vertices[:,1]-vertices[:,0]
    edge2=vertices[:,2]-vertices[:,0]
    area=edge1[:,0]*edge2[:,1]-edge1[:,1]*edge2[:,0]
    useful=np.abs(area)>1e-18
    vertices,triangles,area=vertices[useful],triangles[useful],area[useful]
    edge1,edge2=edge1[useful],edge2[useful]
    observed=[]
    for xi in xmin+(xmax-xmin)*chord:
        dx=xi-vertices[:,0,0]
        dy=y-vertices[:,0,1]
        a=(dx*edge2[:,1]-dy*edge2[:,0])/area
        b=(edge1[:,0]*dy-edge1[:,1]*dx)/area
        weights=np.c_[1-a-b,a,b]
        candidates=np.flatnonzero((weights>=-1e-7).all(axis=1))
        if not candidates.size:
            raise ValueError("tap could not be projected onto the wing surface")
        height=np.einsum("ij,ij->i",weights[candidates],vertices[candidates,:,2])
        facet=candidates[np.argmax(height) if upper else np.argmin(height)]
        observed.append(float(weights[facet]@nodal_cp[triangles[facet]]))
    return observed


def wing(field,g,config,condition):
    m=field.mesh
    pref=config["pressure"]
    qref=.5*config["density"]*magnitude(np.asarray(config["velocity"]))**2
    forces=wall_force(field,g,config,4)/(qref*.7532)
    u=np.asarray(config["velocity"])
    chord_dir=u/magnitude(u)
    lift_dir=np.array([-chord_dir[2],0,chord_dir[0]])
    faces=np.flatnonzero(m.patch==4)
    polygons=[m.face(i) for i in faces]
    points=m.points[np.unique(np.concatenate(polygons))]
    span=float(np.ptp(points[:,1]))
    y0=float(points[:,1].min())
    cp=(surface_values(field,g)[faces]-pref)/qref
    triangles=[]
    total=np.zeros(len(m.points))
    count=np.zeros(len(m.points))
    for nodes,value in zip(polygons,cp):
        total[nodes]+=value
        count[nodes]+=1
        triangles.extend((nodes[0],a,b) for a,b in zip(nodes[1:-1],nodes[2:]))
    triangles=np.asarray(triangles)
    nodal=total/np.maximum(1,count)
    stations=(1,3,5) if condition=="public" else (2,4,6)
    taps={}
    for idx in stations:
        eta=(.20,.44,.65,.80,.90,.95,.99)[idx-1]
        y=y0+eta*span
        for side in ("u","l"):
            real=np.loadtxt(DATA/"m6"/f"cp{idx}{side}.ex")
            chl=real[:,0]
            try:
                observed=_section_taps(m.points,nodal,triangles,y,chl,side=="u")
            except ValueError:
                # An unavailable cut is local to this observable.
                continue
            taps[f"{idx}{side}"]={"chord":chl.tolist(),"actual":observed,"experiment":(-real[:,1]).tolist()}
    return {"cl":float(forces@lift_dir),"cd":float(forces@chord_dir),"taps":taps}


CASES={"cylinder":cylinder,"bend":bend,"step":step,"wing":wing}


def shock_sites(chord,cp):
    x,c=np.asarray(chord,dtype=float),np.asarray(cp,dtype=float)
    if x.ndim!=1 or len(x)<2 or x.shape!=c.shape or not np.isfinite(np.c_[x,c]).all():
        return []
    order=np.argsort(x)
    x,c=x[order],c[order]
    mid=(x[1:]+x[:-1])/2
    d=np.diff(c)
    available=(mid>.12)&(mid<.90)&(d>.10)
    peaks,_=find_peaks(np.r_[0,np.where(available,d,0),0])
    best=sorted((p-1 for p in peaks),key=lambda j:d[j],reverse=True)[:2]
    return sorted(float(mid[j]) for j in best)
