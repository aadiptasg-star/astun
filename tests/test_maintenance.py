import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import command_utils as commands
import memory
import tools
import knowledge
import llm_interface as llm

class Commands(unittest.TestCase):
    def test_exit(self):
        self.assertTrue(commands.is_exit_command("Stop."))
        self.assertFalse(commands.is_exit_command("stop the music"))
        self.assertFalse(commands.is_exit_command("do not stop"))
    def test_confirmation(self):
        self.assertTrue(commands.is_confirmation("Yes, go ahead."))
        for item in ("not yes","yes but don't","no","unsure",None):
            self.assertFalse(commands.is_confirmation(item))
    def test_desktop(self):
        self.assertEqual(commands.parse_desktop_command("open explorer"),("open","file explorer"))
        self.assertIsNone(commands.parse_desktop_command("do not open chrome"))
        self.assertIsNone(commands.parse_desktop_command("how do I take a screenshot"))
    def test_memory(self):
        self.assertEqual(memory.try_parse_remember_command("Remember that my city is Kolkata"),("my city","Kolkata"))
        self.assertIsNone(memory.try_parse_remember_command("Do not remember that my city is Kolkata"))
        with tempfile.TemporaryDirectory() as tmp, patch.object(memory,"DB_PATH",str(Path(tmp)/"test.db")):
            memory.init_db(); memory.save_fact("City","Kolkata")
            self.assertEqual(memory.get_all_facts(),{"city":"Kolkata"})

class Tools(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(len(tools.TOOL_REGISTRY),24)
    def test_mobile_policy(self):
        for name in ("execute_python","write_file","undo_last_change","describe_webcam","place_call","control_tv_power"):
            self.assertTrue(tools.execute_tool(name,{},allowed_tools=tools.MOBILE_ALLOWED).startswith("DENIED"))
    def test_cancel(self):
        self.assertTrue(tools.execute_tool("get_current_time",{},should_cancel=lambda:True).startswith("DENIED"))
    def test_type_validation(self):
        self.assertIn("invalid",tools.execute_tool("set_bluetooth",{"enabled":"false"}))
    def test_file_and_undo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); approved=root/"approved"; approved.mkdir()
            with patch.object(tools,"allowed_roots",return_value=(approved,)), patch.object(tools,"BACKUP_DIR",root/"backups"), patch.object(tools,"UNDO_LOG_PATH",root/"undo.json"), patch.object(tools,"LOG_PATH",root/"actions.jsonl"):
                path=approved/"note.txt"
                self.assertFalse(tools.is_path_allowed(str(root/"outside.txt")))
                self.assertFalse(tools.is_path_allowed(str(approved/".env")))
                self.assertIn("CANCELLED",tools.execute_tool("write_file",{"path":str(path),"content":"old"}))
                self.assertFalse(path.exists())
                self.assertIn("Successfully",tools.execute_tool("write_file",{"path":str(path),"content":"old"},lambda *_:True))
                self.assertIn("Successfully",tools.execute_tool("write_file",{"path":str(path),"content":"new"},lambda *_:True))
                self.assertIn("successful",tools.execute_tool("undo_last_change",{},lambda *_:True))
                self.assertEqual(path.read_text(),"old")
                path.write_text("external")
                self.assertIn("refused",tools.undo_last_change())
                self.assertNotIn("external",(root/"actions.jsonl").read_text())
    def test_python_default(self):
        with patch.dict(os.environ,{"ASTUN_ENABLE_UNSANDBOXED_PYTHON":"0"}):
            self.assertTrue(tools.execute_tool("execute_python",{"code":"print(1)"},lambda *_:True).startswith("DENIED"))

class ModelRouting(unittest.TestCase):
    def test_no_fallback_after_action(self):
        with patch.object(llm,"_get_gemini_response",side_effect=llm.ToolTurnError("check action")), patch.object(llm,"_get_ollama_response") as local:
            self.assertEqual(llm.get_llm_response([{"role":"user","content":"x"}],"","auto"),"check action")
            local.assert_not_called()
    def test_cloud_failure(self):
        with patch.object(llm,"_get_gemini_response",side_effect=RuntimeError()), patch.object(llm,"_get_ollama_response",return_value="local"):
            self.assertEqual(llm.get_llm_response([{"role":"user","content":"x"}],"","auto"),"local")
    def test_no_key_rag(self):
        with patch.dict(os.environ,{"GEMINI_API_KEY":""}):
            self.assertIsNone(knowledge.query_knowledge("x"))
    def test_chunking(self):
        self.assertEqual(knowledge.chunk_text("one two three four",3,1),["one two three","three four"])

if __name__=="__main__":
    unittest.main()
