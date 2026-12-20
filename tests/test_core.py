import tempfile
import unittest
from pathlib import Path
import app

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old=(app.DATA,app.CONFIG,app.PROJECTS,app.LOGS,app.DB_PATH,app.BIBLE_PATH)
        root=Path(self.tmp.name)
        app.DATA=root/"data"; app.CONFIG=app.DATA/"config"
        app.PROJECTS=app.DATA/"projects"; app.LOGS=app.DATA/"logs"
        app.DB_PATH=app.DATA/"test.db"; app.BIBLE_PATH=app.CONFIG/"global_style_bible.md"
        app.prepare_storage(); app.init_db()
    def tearDown(self):
        app.DATA,app.CONFIG,app.PROJECTS,app.LOGS,app.DB_PATH,app.BIBLE_PATH=self.old
        self.tmp.cleanup()
    def test_project_captures_style(self):
        pid=app.create_project("Test Story","fantasy","test")
        row=app.list_projects()[0]
        self.assertEqual(row["id"],pid)
        self.assertEqual(row["style_version"],"1.0")
        self.assertTrue(row["style_hash"])
    def test_style_edit_is_new_version(self):
        app.create_project("Old","mystery")
        self.assertEqual(app.save_style("# New"),"1.1")
        self.assertEqual(app.list_projects()[0]["style_version"],"1.0")
    def test_short_sample_warns(self):
        self.assertTrue(any("ngắn" in x for x in app.diagnose("Một câu.")))

if __name__=="__main__": unittest.main()
