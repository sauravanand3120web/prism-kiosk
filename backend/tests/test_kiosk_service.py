import tempfile
import time
import unittest
from concurrent.futures import Future
from types import SimpleNamespace
from pathlib import Path
from kiosk.database import KioskDatabase
from kiosk.service import KioskService

class FakeMQTT:
    def __init__(self): self.messages=[]
    def publish(self, device_id, suffix, payload): self.messages.append((device_id,suffix,payload)); return True

class KioskServiceTests(unittest.TestCase):
    def test_unknown_card_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            mqtt=FakeMQTT(); service=KioskService(KioskDatabase(str(Path(tmp)/'db.sqlite3')),None,mqtt)
            service.handle_mqtt_event('kiosk-1','rfid',{'card_uid':'BAD'})
            self.assertEqual(mqtt.messages[-1][1],'command')
            self.assertEqual(mqtt.messages[-1][2]['message'],'Unknown card')
            self.assertIsNone(service._consume_pending_student('kiosk-1'))

    def test_known_card_has_one_time_pending_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=KioskDatabase(str(Path(tmp)/'db.sqlite3'))
            sid=db.add_student('aabbcc','STU-1','Student One')
            mqtt=FakeMQTT(); service=KioskService(db,None,mqtt)
            service.handle_mqtt_event('kiosk-1','rfid',{'card_uid':'AABBCC'})
            self.assertEqual(service._consume_pending_student('kiosk-1'),sid)
            self.assertIsNone(service._consume_pending_student('kiosk-1'))


    def test_text_submission_reuses_original_runner_and_persists_sanitized_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=KioskDatabase(str(Path(tmp)/'db.sqlite3'))
            sid=db.add_student('aabbcc','STU-1','Student One')
            mqtt=FakeMQTT()
            result={'report':{'band':'look','label':'Worth a look'},
                    'overall':{'similarity_pct':18.0,'review_count':1},
                    'document_text':'PRIVATE FULL MANUSCRIPT TEXT', 'paragraphs':[{'text':'private'}],
                    'matches':[{'doc_text':'small evidence excerpt'}]}
            record=SimpleNamespace(id='job-123',status='done',result=result,error=None)
            class Runner:
                def start(self, request, owner=None):
                    self.request=request
                    future=Future(); future.set_result(None)
                    return record,future
                def status(self, job_id): return record if job_id=='job-123' else None
            runner=Runner()
            service=KioskService(db,runner,mqtt,reference_dir=tmp,academic_enabled=False)
            submitted=service.submit_text(sid,'kiosk-1','This is a sufficiently long sample manuscript text for testing the kiosk pipeline.','camera','page.jpg',92.0)
            row=db.get_scan(submitted['scan_id'])
            self.assertEqual(row['status'],'done')
            self.assertEqual(row['similarity_pct'],18.0)
            self.assertNotIn('document_text',row['report'])
            self.assertEqual(runner.request.paper[0],'page.txt')
            self.assertTrue(any(suffix=='result' for _,suffix,_ in mqtt.messages))

    def test_pending_rfid_session_expires(self):
        with tempfile.TemporaryDirectory() as tmp:
            service=KioskService(KioskDatabase(str(Path(tmp)/'db.sqlite3')),None)
            service.pending_students['kiosk-1']=('student-id',time.time()-service.pending_ttl_seconds-1)
            self.assertIsNone(service._consume_pending_student('kiosk-1'))

    def test_student_fields_must_not_be_blank(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=KioskDatabase(str(Path(tmp)/'db.sqlite3'))
            with self.assertRaises(ValueError): db.add_student('', 'S1', 'Name')

if __name__ == '__main__': unittest.main()
