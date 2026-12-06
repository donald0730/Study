import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from src.database import StudyDB
from src.supabase_db import SupabaseDB


class StudyDBFileStorageTests(unittest.TestCase):
    def test_store_load_replace_and_delete_local_pdf(self):
        original_cwd = os.getcwd()
        with TemporaryDirectory() as temp_dir:
            os.chdir(temp_dir)
            try:
                db = StudyDB(str(Path(temp_dir) / "app.db"))
                stored_path = db.store_pdf_file("lecture.pdf", b"first version")
                record_id = db.save_pdf_record(
                    "lecture.pdf", stored_path, total_pages=1
                )

                self.assertEqual(db.load_pdf_file(stored_path), b"first version")
                self.assertTrue(db.pdf_file_exists(stored_path))

                db.replace_pdf_file(record_id, "lecture.pdf", b"updated version")
                updated_record = db.get_pdf_record(record_id)
                self.assertNotEqual(updated_record["file_path"], stored_path)
                self.assertEqual(
                    db.load_pdf_file(updated_record["file_path"]), b"updated version"
                )
                self.assertFalse(Path(stored_path).exists())

                db.delete_pdf_record(record_id)
                self.assertFalse(Path(updated_record["file_path"]).exists())
                db.conn.close()
            finally:
                os.chdir(original_cwd)


class SupabaseFileStorageTests(unittest.TestCase):
    @patch("src.supabase_db.create_client")
    def test_storage_upload_and_download_use_private_bucket(self, create_client):
        database_client = Mock()
        storage_client = Mock()
        bucket = storage_client.storage.from_.return_value
        bucket.download.return_value = b"pdf bytes"
        create_client.side_effect = [database_client, storage_client]

        db = SupabaseDB("https://example.supabase.co", "anon-key", "service-key")

        file_path = db.store_pdf_file("lecture.pdf", b"pdf bytes")

        self.assertTrue(file_path.startswith("pdfs/"))
        bucket.upload.assert_called_once()
        self.assertEqual(bucket.upload.call_args.args[1], b"pdf bytes")
        self.assertEqual(db.load_pdf_file(file_path), b"pdf bytes")
        bucket.download.assert_called_once_with(file_path)

    @patch("src.supabase_db.create_client")
    def test_replace_legacy_record_uploads_and_updates_file_reference(self, create_client):
        database_client = Mock()
        storage_client = Mock()
        query = database_client.table.return_value
        query.select.return_value.eq.return_value.limit.return_value.execute.return_value.data = [
            {"file_path": "data/uploads/lecture.pdf"}
        ]
        create_client.side_effect = [database_client, storage_client]

        db = SupabaseDB("https://example.supabase.co", "anon-key", "service-key")
        db.replace_pdf_file(7, "lecture.pdf", b"pdf bytes")

        updated_path = query.update.call_args.args[0]["file_path"]
        self.assertTrue(updated_path.startswith("pdfs/"))
        query.update.return_value.eq.assert_called_once_with("id", 7)
        storage_client.storage.from_.return_value.upload.assert_called_once()

    @patch("src.supabase_db.create_client")
    def test_storage_requires_server_side_service_key(self, create_client):
        create_client.return_value = Mock()
        with patch.dict(os.environ, {"SUPABASE_SERVICE_ROLE_KEY": ""}):
            db = SupabaseDB("https://example.supabase.co", "anon-key")

            with self.assertRaisesRegex(ValueError, "SUPABASE_SERVICE_ROLE_KEY"):
                db.store_pdf_file("lecture.pdf", b"pdf bytes")

    @patch("src.supabase_db.create_client")
    def test_legacy_local_path_requests_reupload(self, create_client):
        create_client.return_value = Mock()
        db = SupabaseDB("https://example.supabase.co", "anon-key")

        with self.assertRaisesRegex(FileNotFoundError, "重新上傳"):
            db.load_pdf_file("data/uploads/lecture.pdf")


if __name__ == "__main__":
    unittest.main()
