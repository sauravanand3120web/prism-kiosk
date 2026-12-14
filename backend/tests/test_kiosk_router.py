import tempfile
from fastapi.testclient import TestClient
from app.factory import create_app
from app.settings import Settings

def test_admin_key_protects_student_enrollment_and_scan_history():
    with tempfile.TemporaryDirectory() as tmp:
        settings=Settings(kiosk_enabled=True,kiosk_sqlite_path=tmp+'/kiosk.sqlite3',
                          kiosk_enrollment_token='test-secret',warmup_models=False,
                          kiosk_mqtt_port=1,academic_enabled=False)
        app=create_app(settings)
        assert str(app.state.kiosk_service.reference_dir).endswith('reference_library')
        with TestClient(app) as client:
            assert client.get('/api/kiosk/status').status_code == 200
            assert client.get('/api/kiosk/scans').status_code == 403
            denied=client.post('/api/kiosk/students',data={
                'card_uid':'AABBCC','student_code':'S-1','display_name':'Student'})
            assert denied.status_code == 403
            enrolled=client.post('/api/kiosk/students',headers={'X-Kiosk-Admin-Key':'test-secret'},data={
                'card_uid':'aabbcc','student_code':'S-1','display_name':'Student'})
            assert enrolled.status_code == 200
            assert client.get('/api/kiosk/scans',headers={'X-Kiosk-Admin-Key':'test-secret'}).json() == []
