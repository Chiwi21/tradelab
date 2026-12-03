"""Regresiones V5: presupuesto declarado, permisos y registro de actividad."""
from __future__ import annotations
import unittest
import tempfile
from datetime import datetime,date
from decimal import Decimal
from pathlib import Path
from sqlalchemy import create_engine,event
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from app.database import Base,get_db
from app.main import app
from app.models import User, Operation, OperationTradeProfile, AuditLog
from app.services.budget_analytics import budget_overview
from seed import create_admin,seed_catalogs,seed_users

class AdminBudgetV5Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.engine=create_engine(f"sqlite:///{Path(self.tmp.name)/'v5.db'}",connect_args={'check_same_thread':False})
        @event.listens_for(self.engine,'connect')
        def _enable_foreign_keys(conn,_):conn.execute('PRAGMA foreign_keys=ON')
        Base.metadata.create_all(self.engine)
        self.Session=sessionmaker(bind=self.engine,autoflush=False,autocommit=False)
        with self.Session() as db:
            create_admin(db)
            cat=seed_catalogs(db);users=seed_users(db,cat)
            importer=users['carlos.import']; exporter=users['maria.export']
            for i,(owner,budget,year,month,type_) in enumerate([
                (importer,Decimal('1000.00'),2026,11,'IMPORT'),
                (importer,Decimal('4000.00'),2026,12,'IMPORT'),
                (exporter,Decimal('100000.00'),2026,12,'EXPORT'),
            ],1):
                op=Operation(code=f'TEST-V5-{i}',user_id=owner.id,type=type_,status='PENDING',operation_date=date(year,month,2),created_at=datetime(year,month,2))
                db.add(op);db.flush()
                db.add(OperationTradeProfile(operation_id=op.id,budget=budget,category='general'))
            db.commit()
        def override():
            with self.Session() as db: yield db
        app.dependency_overrides[get_db]=override
        self.client=TestClient(app,follow_redirects=False,raise_server_exceptions=False)
    def tearDown(self):
        self.client.close();app.dependency_overrides.pop(get_db,None);self.engine.dispose();self.tmp.cleanup()
    def login(self,username,password):
        response=self.client.post('/login',data={'username':username,'password':password})
        self.assertEqual(response.status_code,303,response.text[:1000])
    def test_budget_sum_importers_only_and_months(self):
        with self.Session() as db:
            info=budget_overview(db,months=3,today=date(2026,12,2))
        self.assertEqual(info['total'],Decimal('5000.00'))
        self.assertEqual(info['operations_with_budget'],2)
        self.assertEqual(info['distinct_importers'],1)
        self.assertEqual(info['average_budget'],Decimal('2500.00'))
        self.assertEqual(info['series'][-2]['amount'],Decimal('1000.00'))
        self.assertEqual(info['series'][-1]['amount'],Decimal('4000.00'))
    def test_cost_dashboard_admin_only(self):
        self.login('admin','admin123')
        response=self.client.get('/admin/costos')
        self.assertEqual(response.status_code,200,response.text[:1000])
        self.assertIn('Presupuesto total declarado',response.text)
        self.assertIn('No son pagos',response.text)
        self.client.post('/logout')
        self.login('carlos.import','demo123')
        self.assertEqual(self.client.get('/admin/costos').status_code,403)
    def test_removed_routes_and_combined_activity(self):
        self.login('admin','admin123')
        for url in ['/shipments','/shipments/new','/invoices','/invoices/new','/api/invoices','/api/shipments']:
            self.assertEqual(self.client.get(url).status_code,404,url)
        self.assertEqual(self.client.get('/admin/audit').status_code,303)
        response=self.client.get('/admin/actividad')
        self.assertEqual(response.status_code,200,response.text[:1000])
        self.assertIn('Actividad de usuarios',response.text)
        self.assertIn('Inicio de sesión',response.text)
        self.assertEqual(self.client.get('/alerts?tab=incidents').status_code,303)
        self.assertEqual(self.client.get('/documents').status_code,404)
        self.assertEqual(self.client.get('/api/alerts').status_code,404)

    def test_v6_removed_modules_and_live_planning(self):
        self.login('admin', 'admin123')
        for url in ('/documents','/documents/new','/api/documents','/api/alerts',
                    '/catalogs/document-types','/alerts/generate'):
            self.assertEqual(self.client.get(url).status_code,404,url)
        for url in ('/documents/new','/alerts/generate','/alerts/1/resolve'):
            self.assertEqual(self.client.post(url,data={}).status_code,404,url)
        response=self.client.get('/admin/actividad')
        self.assertEqual(response.status_code,200,response.text[:500])
        self.assertIn('Actividad de usuarios',response.text)
        self.assertNotIn('Incidencias (',response.text)
        dashboard=self.client.get('/dashboard')
        self.assertNotIn('href="/documents"',dashboard.text)
        self.assertNotIn('href="/alerts"',dashboard.text)
        self.assertEqual(self.client.get('/admin/costos').status_code,200)
        with self.Session() as db:
            op=db.query(Operation).filter_by(code='TEST-V5-1').one()
            opid=op.id
        page=self.client.get(f'/operations/{opid}/expediente')
        self.assertEqual(page.status_code,200,page.text[:500])
        self.assertNotIn('Documentación obligatoria revisada',page.text)
        page=self.client.get(f'/operations/{opid}')
        self.assertEqual(page.status_code,200,page.text[:500])
        self.assertIn('Diagnóstico preliminar',page.text)
        self.assertNotIn('id="documentos"',page.text)

    def test_saved_comparison_generates_activity(self):
        from app.routers.planning import defaults_for
        self.login('carlos.import', 'demo123')
        with self.Session() as db:
            op = db.query(Operation).filter_by(code='TEST-V5-1').one()
            operation_id=op.id
        values=defaults_for(None)
        values.update({'name':'Cotización aérea A', 'mode':'AIR', 'freight_rate':'4.5'})
        response=self.client.post(f'/operations/{operation_id}/comparar', data=values)
        self.assertEqual(response.status_code,303,response.text[:500])
        with self.Session() as db:
            entry=db.query(AuditLog).filter_by(entity='freight_comparisons',action='CREATE').one()
            self.assertIn('Cotización aérea A',entry.detail)
        self.client.post('/logout')
        self.login('admin','admin123')
        result=self.client.get('/admin/actividad')
        self.assertIn('Cotización aérea A',result.text)
