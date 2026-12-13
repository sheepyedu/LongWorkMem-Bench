import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from drawings import drawing_graph,nameplate,path_tags
from forecast_contract import action_values,alarms,FormatError,table,trace_window
from telemetry import clean_index, read_slice, timestamp


class ArchiveReader(unittest.TestCase):
    def test_preserves_clock_anomalies_and_missing_samples(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"room.csv"
            path.write_text("tick,valve,return_k\n1,0.4,321\n2,,NA\n2,0.5,322\n")
            data=read_slice(path)
            self.assertEqual(data.column("valve"),[0.4,None,0.5])
            self.assertEqual(len(data.issues),1)
            self.assertEqual([r["return_k"] for r in clean_index(data.rows)],[321,322])

    def test_utc_equivalence(self):
        self.assertEqual(timestamp("2025-01-01T14:00:00+02:00"),timestamp("2025-01-01T12:00:00Z"))
        with self.assertRaises(ValueError):
            timestamp("2025-01-01T14:00:00")

    def test_explicit_table_with_reordered_channels(self):
        values={"measurements":{"channels":["power","supply"],"rows":[[0,"341"],[0.4,None]]}}
        rows,events=table(values,["supply","power"],3)
        self.assertEqual(rows,[{"supply":341,"power":0},{"supply":None,"power":0.4},
                               {"supply":None,"power":None}])
        self.assertEqual(events,[])
        self.assertEqual(alarms([{"tick":0,"event":"MOVE"}],2)[0]["offset"],0)

    def test_drawing_reserves_are_explicit(self):
        records=[{"tag":"s1","from":"a","to":"b","book_position":"service"},
                 {"tag":"s2","from":"b","to":"c","book_position":"reserve"}]
        self.assertIsNone(path_tags(drawing_graph(records),"a","c"))
        self.assertEqual(path_tags(drawing_graph(records,include_reserves=True),"a","c"),["s1","s2"])
        self.assertEqual(nameplate({"length":0.21,"length_unit":"km","tag":"s1"})["length_m"],210.)

    def test_trace_windows_keep_last_duplicate_and_missing_ticks(self):
        rows=[{"tick":4,"return":324.3},{"tick":2,"return":323.1},
              {"tick":2,"return":323.9},{"tick":5,"return":324.7}]
        frozen=list(rows)
        self.assertEqual(trace_window(rows,2,5,["return"]),[
            {"tick":2,"return":323.9},{"tick":3,"return":None},{"tick":4,"return":324.3}])
        self.assertEqual(rows,frozen)

    def test_actions_preserve_idle_storage_and_reject_missing_required_channels(self):
        schedule={"battery":.5,"tank":.5,"pump":.55}
        self.assertEqual(action_values({"pump":".60"},schedule),schedule|{"pump":.6})
        for command in ({"battery":True},{"tank":None},{"pump":-1},{"pump":float("inf")},
                        {"unknown":.5}):
            with self.subTest(command=command),self.assertRaises(FormatError):
                action_values(command,schedule)
        with self.assertRaises(FormatError):
            action_values({"pump":.6},schedule,required=["battery"])

    def test_event_clock_is_relative_to_the_forecast(self):
        raw=[{"offset":1,"event":"OLTC_MOVE","point":"local"},
             {"tick":0,"event":"INV_Q_CLAMP"},{"offset":12,"event":"late"},
             {"tick":False,"event":"flag"},{"event":None}]
        normalized=alarms(raw,12)
        self.assertEqual([e["offset"] for e in normalized],[0,1])
        self.assertEqual(normalized[-1]["point"],"local")


if __name__=="__main__":
    unittest.main()
