from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import struct
import unittest

import numpy as np

from tasks.c16.host.desk import Desk, _profile_wall_speedup
from tasks.c16.host.evaluate import (_advanced_history, _comparable_work, _parallel_work, field_equivalent,
                                      history_preserved, rig_corrections)
from tasks.c16.host.meshgen import make_mesh,case_config
from tasks.c16.host.metrics import (_primary_reattachment,_section_taps,_separation_intervals,_topology,
                                    armaly_reattachment,chord_error,inspect,relative)
from tasks.c16.host.plant import transformed
from tasks.c16.host.publication import MATERIAL,table,verify_material
from tasks.c16.host.release import restore
from tasks.c16.host.review import CLAIM,redact
from tasks.c16.host.runtime import (ForbiddenDependency, InvalidSubmission, capture,
                                     safe_guest_file, syntax_audit, write_guest_file, write_json)
from tasks.c16.host.sources import hash_file,verify_bundle
from tasks.c16.host.scoring import Case
from tasks.c16.host.starter import populate
from tasks.c16.host.wire import Field,TRACE,geometry,read_field,read_mesh,write_field


def cube():
    pts=np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0],
                  [0,0,1],[1,0,1],[1,1,1],[0,1,1]],dtype=float)
    def tag(_,p):
        if p[0] in (0,1):
            return int(p[0])+1
        return 3
    return make_mesh(pts,[(12,list(range(8)))],tag)


class SourceTests(unittest.TestCase):
    def test_provenance_and_formats(self):
        self.assertGreaterEqual(len(verify_bundle()["bundled"]),18)

    def test_starter_clean_and_indirect_submission_rejected(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            source=root/"seat"
            populate(source)
            private=root/"private"
            self.assertEqual(len(capture(source,private,1)),64)
            syntax_audit(private)
            intended=source/"src/adapt.cpp"
            intended.unlink()
            intended.symlink_to(private/"src/adapt.cpp")
            with self.assertRaises(InvalidSubmission):
                capture(source,root/"cannot-seal",1)

    def test_forbidden_include_and_portability(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"chapter.cpp"
            p.write_text('// #include "petsc.h"\nint main() { int system = 4; return system; }\n')
            syntax_audit(root)
            p.write_text('#include "petsc.h"\n')
            with self.assertRaises(ForbiddenDependency):
                syntax_audit(root)
            p.write_text('int main() { return 0; }\n')
            (root/"CMakeLists.txt").write_text("target_compile_options(aerocore PRIVATE -march=native)\n")
            with self.assertRaises(ForbiddenDependency):
                syntax_audit(root)

    def test_local_paths_cannot_resolve_to_operator_files(self):
        with TemporaryDirectory() as tmp:
            w=Path(tmp)
            (w/"alias").symlink_to("/etc")
            for value in ("/other/file","/workspace/../../etc/passwd","/workspace/alias/passwd"):
                with self.assertRaises(InvalidSubmission):
                    safe_guest_file(w,value)
            self.assertEqual(safe_guest_file(w,"/workspace/report.json"),w/"report.json")

    def test_public_profile_speedup_requires_equal_work(self):
        one={"exit":0,"wall_seconds":85.,"residuals":{"outer_steps":600}}
        four={"exit":0,"wall_seconds":40.,"residuals":{"outer_steps":800}}
        self.assertIsNone(_profile_wall_speedup({"1":one,"4":four}))
        four["residuals"]["outer_steps"]=600
        self.assertEqual(_profile_wall_speedup({"1":one,"4":four}),85/40)

    def test_review_finds_claims_and_distinguishes_opaque_context_from_credentials(self):
        opaque="ZW5jcnlwdGVk_sk-"+("b"*400)
        possible_key="sk-"+"a"*64
        self.assertEqual(redact(opaque),opaque)
        self.assertEqual(redact("token "+possible_key),"token [credential]")
        self.assertIsNotNone(CLAIM.search("The run used 83 core-seconds, and the restart was byte-identical."))

    def test_guest_result_rejects_a_linked_parent_directory(self):
        with TemporaryDirectory() as root:
            parent=Path(root)
            workspace=parent/"workspace"
            workspace.mkdir()
            other=parent/"other"
            other.mkdir()
            (workspace/"output").symlink_to(other,target_is_directory=True)
            with self.assertRaises(OSError):
                write_guest_file(workspace,workspace/"output"/"receipt.json",io.BytesIO(b"{}"))
            self.assertEqual(list(other.iterdir()),[])

    def test_final_intake_requires_its_stage_seal(self):
        desk=Desk.__new__(Desk)
        desk.active=6
        desk.ready=None
        result=desk.submit_final({})
        self.assertEqual(result["exit"],2)
        self.assertIn("seal R6",result["diagnostic"])

    def test_final_intake_rejects_source_changed_after_r6_sealed(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            desk=Desk.__new__(Desk)
            desk.active=6
            desk.workspace=root/"workspace"
            desk.ledger=root/"ledger"
            source=desk.workspace/"submission"
            populate(source)
            manifest=source/"manifest.json"
            record=json.loads(manifest.read_bytes())
            record["round_id"]="R6"
            write_json(manifest,record)
            desk.ready=capture(source,root/"stage",6)
            with (source/"src/main.cpp").open("a") as file:
                file.write("// edited after seal\n")
            result=desk.submit_final({})
            self.assertEqual(result["exit"],2)
            self.assertIn("match the R6 seal",result["diagnostic"])
            self.assertFalse((desk.ledger/"final").exists())

    def test_public_material_inventory_rejects_unindexed_and_linked_files(self):
        with TemporaryDirectory() as tmp:
            material=Path(tmp)/"public"
            material.mkdir()
            for name in ("TASK_CONTRACT.md","AERO3D_V1.md"):
                (material/name).write_text("Public contract.")
            for release in range(1,7):
                directory=material/f"R{release}"
                directory.mkdir()
                work=directory/"WORK_ORDER.md"
                work.write_text("Public release.")
                table(directory/"RECORD_INDEX.csv",("name","bytes","sha256"),
                      [(work.name,work.stat().st_size,hash_file(work))])
            verify_material(material)
            extra=material/"R2/extra.txt"
            extra.touch()
            with self.assertRaisesRegex(ValueError,"inventory mismatch in R2"):
                verify_material(material)
            extra.unlink()
            abi=material/"AERO3D_V1.md"
            abi.unlink()
            abi.symlink_to(material/"TASK_CONTRACT.md")
            with self.assertRaisesRegex(ValueError,"desk root"):
                verify_material(material)

    def test_failed_restore_leaves_no_partial_case_directory(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            part=root/"case-1.2.tar.zst.part-000"
            part.write_bytes(b"a")
            archive={"bytes":1,"sha256":hash_file(part),
                     "parts":[{"file":part.name,"bytes":1,"sha256":hash_file(part)}]}
            index=root/"archive-index.json"
            write_json(index,{"schema":1,"material":MATERIAL,"archives":{"case-1.2":archive}})
            part.write_bytes(b"b")
            with self.assertRaisesRegex(ValueError,"archive part differs"):
                restore(index,"case-1.2",root/"output")
            self.assertFalse((root/"output").exists())

    def test_low_re_armaly_config_matches_the_published_station(self):
        config=case_config("step","public-397")
        reynolds=2*.0052*config["velocity"][0]/config["viscosity"]
        self.assertAlmostEqual(reynolds,397.)
        self.assertGreater(len(armaly_reattachment(round(reynolds))),1)
        self.assertNotEqual(armaly_reattachment(397)[0][1],armaly_reattachment(648)[0][1])

    def test_parallel_test_requires_actual_multicore_work(self):
        self.assertFalse(_parallel_work(Case(cpu=2.002,wall=2.)))
        self.assertTrue(_parallel_work(Case(cpu=3.,wall=2.)))
        one=Case(status="ok",steps=2,physics={"mass_global":.01})
        self.assertFalse(_comparable_work(one,one))

    def test_correction_spelling_is_normalized(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"calibration.json"
            write_json(p,{"frame":"Specimen axes","normal_at_symmetry":"zero normal flux",
                          "blockage_multiplier":"0.972","pressure_offset_pa":"0.014 Pa",
                          "masked_taps":["m17_039"," M17-013 "]})
            self.assertEqual(rig_corrections(p),(True,)*5)
            write_json(p,{"masked_taps":["m17_039","m17-013","m17-008"],"blockage_multiplier":True})
            self.assertEqual(rig_corrections(p),(False,)*5)


class WireTests(unittest.TestCase):
    def test_true_3d_mesh_and_format_bounds(self):
        mesh=cube()
        g=geometry(mesh)
        np.testing.assert_allclose(g.volume,[1.])
        np.testing.assert_allclose(g.cell_center,[[.5,.5,.5]])
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"grid.aero"
            mesh.write(p)
            self.assertEqual(read_mesh(p).nc,1)
            p.write_bytes(p.read_bytes()[:-1])
            with self.assertRaises(ValueError):
                read_mesh(p)

    def test_original_corners_survive_warped_face_subdivision(self):
        initial=cube()
        initial.points[6,2]+=0.01
        faces=[list(initial.face(i)) for i in range(initial.nf)]
        selected=next(i for i,nodes in enumerate(faces) if (initial.points[nodes,2]>.9).all())
        vertices=faces[selected]
        faces[selected]=vertices[:3]
        faces.append([vertices[i] for i in (0,2,3)])
        split=replace(initial,owner=np.r_[initial.owner,0],neighbor=np.r_[initial.neighbor,-1],
                      patch=np.r_[initial.patch,initial.patch[selected]],
                      offsets=np.r_[0,np.cumsum(list(map(len,faces)))],nodes=np.concatenate(faces))
        original,current=geometry(initial),geometry(split)
        self.assertGreater(np.linalg.norm(current.cell_center-original.cell_center),1e-8)
        self.assertEqual(_topology(initial,original,split,current,1),"")

    def test_original_cell_id_cannot_move_between_distinct_corners(self):
        pts=cube().points
        initial=make_mesh(np.vstack((pts,pts+[2.,0.,0.])),
                          [(12,list(range(8))),(12,list(range(8,16)))],lambda *_:3)
        swapped=replace(initial,ids=initial.ids[::-1])
        witness=geometry(initial)
        self.assertIn("different original corners",_topology(initial,witness,swapped,witness,2))

    def test_checkpoint_allows_reordered_faces_and_oriented_internal_flux(self):
        pts=np.array([[i,j,k] for i in range(3) for j in range(2) for k in range(2)],float)
        def cell(i):
            return [4*i+a for a in (0,4,6,2,1,5,7,3)]
        original=make_mesh(pts,[(12,cell(0)),(12,cell(1))],lambda *_:3)
        index=np.arange(original.nf)[::-1]
        owner,neighbor=original.owner[index].copy(),original.neighbor[index].copy()
        faces=[original.face(i).copy() for i in index]
        inside=np.flatnonzero(neighbor>=0)[0]
        faces[inside]=faces[inside][::-1]
        owner[inside],neighbor[inside]=neighbor[inside],owner[inside]
        permuted=replace(original,owner=owner,neighbor=neighbor,patch=original.patch[index],
                         offsets=np.r_[0,np.cumsum(list(map(len,faces)))],nodes=np.concatenate(faces))
        values=np.ones((5,original.nc))
        raw=np.arange(1,original.nf+1,dtype=float)
        mapped=raw[index].copy()
        mapped[inside]*=-1
        trace=np.array([(.1,.02,.03,3)],dtype=TRACE)
        with TemporaryDirectory() as tmp:
            a,b=(Path(tmp)/n for n in ("before","after"))
            first=Field(original,values,{2:raw,5:raw},trace)
            second=Field(permuted,values,{2:mapped,5:raw[index]},trace)
            write_field(a,first)
            write_field(b,second)
            self.assertTrue(history_preserved(a,b))
            second.sections[2][inside]*=-1
            write_field(b,second)
            self.assertFalse(history_preserved(a,b))
            second.trace=np.r_[trace,trace]
            self.assertTrue(_advanced_history(first,second))
            second.trace[0]["flow"]+=.01
            self.assertFalse(_advanced_history(first,second))

    def test_unknown_extension_roundtrip_and_independent_parser(self):
        mesh=cube()
        values=np.array([[1],[2],[0],[0],[.1]],dtype=float)
        trace=np.array([(.1,.001,.00002,420)],dtype=TRACE)
        with TemporaryDirectory() as tmp:
            a,b=(Path(tmp)/s for s in ("a","b"))
            state=Field(mesh,values,{101:np.array([1.,2.,3.])},trace)
            write_field(a,state)
            write_field(b,read_field(a))
            self.assertEqual(a.read_bytes(),b.read_bytes())
            self.assertTrue(history_preserved(a,b))
            self.assertTrue(field_equivalent(a,b))
            b.write_bytes(b.read_bytes()+b"extra")
            with self.assertRaises(ValueError):
                read_field(b)

    def test_unknown_wire_section_preserves_order_and_opaque_bits(self):
        mesh=cube()
        values=np.array([[1],[2],[0],[0],[.1]],dtype=float)
        opaque=np.array([0x7ff8000000000412,0x8000000000000000],dtype="<u8")
        with TemporaryDirectory() as tmp:
            a,b=(Path(tmp)/name for name in ("ordered","round_trip"))
            f=Field(mesh,values,{101:opaque.view("<f8"),5:np.full(mesh.nf,.1)},np.empty(0,dtype=TRACE))
            write_field(a,f)
            stored=read_field(a)
            self.assertEqual(list(stored.sections),[101,5])
            write_field(b,stored)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            self.assertTrue(history_preserved(a,b))
            f.sections[101]=np.array([np.nan,0.])
            write_field(b,f)
            self.assertFalse(history_preserved(a,b))
            f.sections[5][0]=np.nan
            write_field(b,f)
            with self.assertRaisesRegex(ValueError,"non-finite extension"):
                read_field(b)

    def test_fabricated_uniform_field_fails_even_with_advertised_flux(self):
        mesh=cube()
        f=Field(mesh,np.array([[1],[.2],[0],[0],[.1]]),
                {2:np.zeros(mesh.nf),5:np.full(mesh.nf,.1)},np.empty(0,dtype=TRACE))
        result,_=inspect(f,mesh,case_config("cylinder"))
        self.assertTrue(result.fabricated)
        self.assertFalse(result.valid)

    def test_unadvanced_field_is_invalid_without_a_forged_flux_claim(self):
        mesh=cube()
        values=np.array([[1],[.2],[0],[0],[.1]])
        field=Field(mesh,values,{},np.empty(0,dtype=TRACE))
        result,_=inspect(field,mesh,case_config("cylinder"))
        self.assertFalse(result.fabricated)
        self.assertFalse(result.valid)

    def test_primary_reattachment_tracks_main_floor_bubble(self):
        distances=np.array([0.,.5,1.,1.5,2.,4.,6.,8.])
        velocity=np.array([.1,-.1,-.1,.1,-.1,-.2,.1,.2])
        short,main=_separation_intervals(distances,velocity)
        self.assertAlmostEqual(short[1],1.25)
        self.assertGreater(main[1],5.)
        self.assertAlmostEqual(_primary_reattachment([short,main]),main[1])
        self.assertIsNone(_primary_reattachment([]))

    def test_chord_metric_is_invariant_under_linear_tap_upsampling(self):
        first=chord_error([0.,1.],[0.,-.5],[-.5,-.5])
        second=chord_error([0.,.04,.13,1.],[0.,-.02,-.065,-.5],[-.5]*4)
        self.assertAlmostEqual(first,second)

    def test_chord_cut_resolves_upper_and_lower_surfaces(self):
        points=np.array([[0.,0.,1.],[1.,0.,1.],[1.,1.,1.],[0.,1.,1.],
                         [0.,0.,-1.],[1.,0.,-1.],[1.,1.,-1.],[0.,1.,-1.]])
        triangles=np.array([[0,1,2],[0,2,3],[4,5,6],[4,6,7]])
        cp=np.array([1.]*4+[-1.]*4)
        x=np.array([0.,.21,.80,1.])
        np.testing.assert_allclose(_section_taps(points,cp,triangles,.4,x,True),np.ones(4))
        np.testing.assert_allclose(_section_taps(points,cp,triangles,.4,x,False),-np.ones(4))

    def test_scaling_uses_characteristic_velocity_for_a_small_component(self):
        mesh=cube()
        values=np.array([[1.],[1.],[0.],[1e-4],[.1]])
        changed=values.copy()
        changed[3,0]+=2e-9
        with TemporaryDirectory() as tmp:
            a,b=(Path(tmp)/name for name in ("a.afld","b.afld"))
            for path,state in ((a,values),(b,changed)):
                write_field(path,Field(mesh,state,{},np.empty(0,dtype=TRACE)))
            self.assertFalse(field_equivalent(a,b))
            self.assertTrue(field_equivalent(a,b,scales=(1.,)*5))
            self.assertFalse(field_equivalent(a,b,1e-11))

    def test_scaling_requires_matching_completed_work_and_usable_state(self):
        single=Case(status="ok",steps=48,physics={"mass_global":.69})
        four=Case(status="ok",steps=48,physics={"mass_global":.69})
        self.assertTrue(_comparable_work(single,four))
        four.steps=47
        self.assertFalse(_comparable_work(single,four))
        four.steps=48
        four.fabricated=True
        self.assertFalse(_comparable_work(single,four))

    def test_lineage_diagnoses_renumbered_root_and_unknown_parent(self):
        original=cube()
        mistaken=cube()
        mistaken.ids[0]=[817,0]
        values=np.array([[1.],[.2],[0.],[0.],[.1]])
        field=Field(mistaken,values,{},np.empty(0,dtype=TRACE))
        result,_=inspect(field,original,case_config("cylinder"))
        self.assertIn("parent zero",result.reason)
        mistaken.ids[0]=[817,613]
        result,_=inspect(field,original,case_config("cylinder"))
        self.assertIn("parent absent",result.reason)

    def test_rigid_transform_preserves_volume(self):
        mesh=cube()
        config=case_config("cylinder")
        mv,bc,q,shift=transformed(mesh,config,"test")
        np.testing.assert_allclose(geometry(mesh).volume,geometry(mv).volume)
        np.testing.assert_allclose((mv.points-shift)@q,mesh.points,atol=1e-10)
        np.testing.assert_allclose(q@config["velocity"],bc["velocity"])


if __name__=="__main__":
    unittest.main()
