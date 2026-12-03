"""Regresiones del panel de roles y conversaciones de soporte (SQLite temporal)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.database import Base, get_db
from app.main import app
from app.models import SupportMessage, SupportTicket, User, AuditLog
from app.security import hash_password


class SupportConversationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.engine = create_engine(
            'sqlite:///' + str(Path(cls.tmp.name) / 'support.db'),
            connect_args={'check_same_thread': False},
        )

        @event.listens_for(cls.engine, 'connect')
        def enable_fks(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')

        Base.metadata.create_all(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)
        with cls.Session() as db:
            db.add_all([
                User(username='support.admin', password_hash=hash_password('testadmin12'), role='ADMIN', is_active=True),
                User(username='support.importer', password_hash=hash_password('testuser12'), role='IMPORTER', is_active=True),
                User(username='support.other', password_hash=hash_password('testother12'), role='IMPORTER', is_active=True),
            ])
            db.commit()

        def override_db():
            db = cls.Session()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_db
        cls.client = TestClient(app, follow_redirects=False, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        app.dependency_overrides.pop(get_db, None)
        cls.engine.dispose()
        cls.tmp.cleanup()

    def login(self, username: str, password: str):
        self.client.post('/logout')
        r = self.client.post('/login', data={'username': username, 'password': password})
        self.assertEqual(r.status_code, 303, r.text[:500])

    def test_01_reply_open_close_reopen_and_authorization(self):
        self.login('support.importer', 'testuser12')
        response = self.client.post('/ayuda', data={
            'subject': 'Documentación de mi carga',
            'message': '¿Qué documento debo adjuntar para importar mi mercancía?',
        })
        self.assertEqual(response.status_code, 303)
        with self.Session() as db:
            ticket = db.query(SupportTicket).one()
            ticket_id = ticket.id

        # Un importador diferente no puede escribir ni reabrir tickets ajenos.
        self.login('support.other', 'testother12')
        self.assertEqual(self.client.post(f'/ayuda/{ticket_id}/reply', data={'message': 'No debo acceder'}).status_code, 403)
        self.assertEqual(self.client.post(f'/ayuda/{ticket_id}/reopen').status_code, 403)
        self.assertEqual(self.client.get('/admin/soporte').status_code, 403)

        self.login('support.admin', 'testadmin12')
        dashboard = self.client.get('/dashboard')
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn('Supervisión de International Trade', dashboard.text)
        self.assertNotIn('href="/herramientas/calculadora"', dashboard.text)
        self.assertEqual(self.client.get('/admin/users/new').status_code, 404)
        self.assertEqual(self.client.post('/admin/users/new').status_code, 404)

        response = self.client.post(f'/admin/soporte/{ticket_id}/reply', data={
            'message': 'Primero necesitamos revisar la documentación del proveedor.',
        })
        self.assertEqual(response.status_code, 303)
        self.assertIn('Primero necesitamos revisar', self.client.get('/admin/soporte').text)
        self.assertEqual(self.client.post(f'/admin/soporte/{ticket_id}/close').status_code, 303)
        with self.Session() as db:
            ticket = db.get(SupportTicket, ticket_id)
            self.assertEqual(ticket.status, 'CLOSED')
            self.assertEqual(db.query(SupportMessage).count(), 1)
            self.assertEqual(db.query(AuditLog).filter_by(entity='support_tickets', action='REPLY').count(), 1)

        self.login('support.importer', 'testuser12')
        help_page = self.client.get('/ayuda')
        self.assertEqual(help_page.status_code, 200)
        self.assertIn('Primero necesitamos revisar', help_page.text)
        self.assertIn('Resuelta', help_page.text)
        # Las solicitudes cerradas no admiten mensajes hasta reabrirse.
        self.assertEqual(self.client.post(f'/ayuda/{ticket_id}/reply', data={'message': 'Seguimiento'}).status_code, 303)
        with self.Session() as db:
            self.assertEqual(db.query(SupportMessage).count(), 1)
        self.assertEqual(self.client.post(f'/ayuda/{ticket_id}/reopen').status_code, 303)
        self.assertEqual(self.client.post(f'/ayuda/{ticket_id}/reply', data={'message': 'Adjuntaré el documento cuando lo tenga.'}).status_code, 303)
        with self.Session() as db:
            ticket = db.get(SupportTicket, ticket_id)
            self.assertEqual(ticket.status, 'OPEN')
            self.assertEqual(db.query(SupportMessage).count(), 2)
        self.assertIn('Adjuntaré el documento', self.client.get('/ayuda').text)

    def test_02_input_validation_for_reply(self):
        self.login('support.admin', 'testadmin12')
        with self.Session() as db:
            ticket = db.query(SupportTicket).one()
            ticket_id = ticket.id
        result = self.client.post(f'/admin/soporte/{ticket_id}/reply', data={'message': '   '})
        self.assertEqual(result.status_code, 303)
        result = self.client.post(f'/admin/soporte/{ticket_id}/reply', data={'message': 'x' * 3200})
        self.assertEqual(result.status_code, 303)
        with self.Session() as db:
            self.assertEqual(db.query(SupportMessage).count(), 2)


if __name__ == '__main__':
    unittest.main()
