"""Data-first UI and subprocess contracts; no real vendor execution."""
import io
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from service.control_cli import build_parser,STATES
from service.terminal_workspace import Workspace,CommandJob,run_workspace,lines_for,render
from service.terminal_menu import read_key
from test_terminal_menu import Keys,Screen


class Backend:
    def __init__(self):self.calls=[];self.points=[]
    def query(self,args):
        self.calls.append(args)
        command=args[0]
        if command=='runs':return [{'name':'demo','status':'ready','route':'mosaic'}]
        if command=='status':
            if len(args)>1:return {'name':'demo','status':'ready','stages':[{'key':'model','status':'pending'}]}
            return {'objects_by_kind':{'dashboard':2}}
        if command=='list':return [
            {'id':'dashboard:1','name':'Finance','kind':'dashboard','state':'not_migrated'},
            {'id':'worksheet:2','name':'Network','kind':'worksheet','state':'candidate'}]
        if command=='show':return {'id':args[1],'detail':'Visible immediately'}
        if command=='reviews':return [{'review_id':'review:1','code':'LOD','status':'pending_human_review','detail':'Grain requires review'}]
        if command=='artifacts':return {'artifacts':[{'path':'extraction/workbook_ir.json','bytes':200}]}
        if command=='inspect':return {'fields':[{'name':'Requests','formula':'COUNT([key])'}]}
        if command=='doctor':return {'checks':[{'check':'Python','available':True,'detail':'Local dependency'}]}
        if command=='glossary':return [{'key':'grain','title':'Grain','section':'terms','description':'Level of aggregation'}]
        if command=='debug':
            if len(args)>2 and args[2]=='breakpoints':
                self.points=args[-1].split(',') if args[-1] else []
            return {'run':'demo','status':'ready','next_stage':'model','breakpoints':self.points,
                'context':{'route':'mosaic'},'target':{},'snapshots':[],
                'stages':[{'key':'extract','title':'Extract','status':'succeeded'},
                          {'key':'model','title':'Deploy model','status':'pending'}]}
        raise AssertionError(args)


class Terminal(Keys):
    KEY_PPAGE,KEY_NPAGE=339,338
    KEY_F2,KEY_F3,KEY_F4=266,267,268

class Display(Screen):
    def timeout(self,value):pass


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.backend=Backend();self.app=Workspace(Path('.'),build_parser(),STATES,self.backend,color=False)
    def test_browsing_pages_immediately_queries_and_inspects_actual_records(self):
        for page,command in [('Inventory','list'),('Pipeline','runs'),('Reviews','reviews'),('Artifacts','artifacts'),('Debug','debug')]:
            self.app.navigate(page)
            self.assertTrue(self.app.view.rows,page)
            self.assertTrue(any(c[0]==command for c in self.backend.calls))
            self.assertIsNotNone(self.app.detail)
        self.assertIsNone(self.app.job)
        self.assertFalse(any(c[0] in ('run','resume','plan') for c in self.backend.calls))
    def test_inventory_selection_updates_details_without_a_submit_step(self):
        self.app.navigate('Inventory')
        self.assertEqual(self.app.detail['id'],'dashboard:1')
        self.app.move_row(1)
        self.assertEqual(self.app.detail['id'],'worksheet:2')
        self.assertEqual(self.backend.calls[-1],['show','worksheet:2'])
    def test_search_filters_data_and_empty_page_is_descriptive(self):
        self.app.navigate('Inventory');self.app.search='Network'
        self.assertEqual([r.key for r in self.app.visible_rows()],['worksheet:2'])
        self.app.load_detail();self.assertEqual(self.app.detail['id'],'worksheet:2')
        self.app.search='not present';self.app.load_detail()
        self.assertEqual(self.app.visible_rows(),[]);self.assertIn('note',self.app.detail)
    def test_breakpoint_toggle_is_a_local_debug_configuration_action(self):
        self.app.navigate('Debug');self.app.toggle_breakpoint()
        self.assertEqual(self.backend.points,['model'])
        self.app.toggle_breakpoint();self.assertEqual(self.backend.points,[])
        self.assertIsNone(self.app.job)
    def test_keyboard_tab_and_enter_open_data_without_a_command_form(self):
        # Open the first run directly, move through Inventory to Artifacts,
        # expand the selected JSON, return, exit.
        screen=Display([10,Terminal.KEY_RIGHT,Terminal.KEY_RIGHT,10,27,ord('q')],height=32,width=130)
        with patch('service.terminal_workspace.form',side_effect=AssertionError('Unexpected form')):
            self.assertEqual(run_workspace(screen,Terminal,self.app),0)
        self.assertEqual(self.app.page,'Artifacts');self.assertEqual(self.app.run,'demo')
        self.assertTrue(any(c[0]=='inspect' for c in self.backend.calls))
    def test_resize_and_no_color_do_not_destroy_workspace(self):
        screen=Display([Terminal.KEY_RESIZE,ord('q')],height=10,width=40)
        self.assertEqual(run_workspace(screen,Terminal,self.app),0)
        self.assertTrue(any('Resize' in str(line) for line in screen.lines))
    def test_raw_csi_arrow_is_navigation_rather_than_escape_exit(self):
        with patch.object(Terminal,'ungetch',create=True):
            screen=Display([27,ord('['),ord('C')])
            self.assertEqual(read_key(screen,Terminal),Terminal.KEY_RIGHT)
    def test_execution_is_an_explicit_job_and_does_not_block_navigation(self):
        with patch('service.terminal_workspace.CommandJob') as job:
            job.return_value.code=None
            self.app.navigate('Debug');self.app.debug_action('step')
            job.assert_called_once_with(Path('.'),['debug','demo','step'])
            self.app.navigate('Inventory')
            self.assertEqual(self.app.detail['id'],'dashboard:1')
            self.app.debug_action('continue');self.assertEqual(job.call_count,1)
    def test_missing_dependencies_are_rendered_as_checks(self):
        self.app.navigate('Tools');self.assertEqual(self.app.view.rows[0].key,'Python')
    def test_document_wrapping_preserves_values_and_handles_tiny_widths(self):
        self.assertTrue(lines_for({'formula':'COUNT([unique_key])'},12))
        self.assertTrue(lines_for('x'*100,1))


class JobTests(unittest.TestCase):
    def test_real_child_streams_output_and_returns_structured_result(self):
        with tempfile.TemporaryDirectory() as folder:
            job=CommandJob(folder,['debug','demo','status'],command=[sys.executable,'-u','-c',
                "print('Stage progress'); print('{\"run\":\"demo\",\"status\":\"ready\"}')"])
            deadline=time.monotonic()+5
            while job.poll() is None and time.monotonic()<deadline:time.sleep(.01)
            self.assertEqual(job.code,0);self.assertEqual(job.result['run'],'demo')
            self.assertIn('Stage progress',job.lines);self.assertEqual(job.run_name,'demo')
    def test_interrupt_is_delivered_to_child_process_group(self):
        with tempfile.TemporaryDirectory() as folder:
            job=CommandJob(folder,['debug','demo','continue'],command=[sys.executable,'-u','-c',
                "import signal,time; signal.signal(signal.SIGINT,lambda *a:exit(130)); print('READY'); time.sleep(10)"])
            deadline=time.monotonic()+5
            while 'READY' not in job.lines and time.monotonic()<deadline:job.poll();time.sleep(.01)
            self.assertIn('READY',job.lines);job.interrupt()
            while job.poll() is None and time.monotonic()<deadline:time.sleep(.01)
            self.assertEqual(job.code,130)

if __name__=='__main__':unittest.main()
