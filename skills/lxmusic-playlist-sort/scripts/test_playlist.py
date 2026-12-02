"""Offline behavior tests, no accounts or network required."""
import contextlib
import copy
import gzip
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as A
import unittest
import playlist as p

class RoundTrip(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root/'input.lxmc'
        self.run = self.root/'run'
        self.data = self.root/'data'
        self.songs = [dict(id=str(i), source='wy', name=n, singer='Artist', interval='03:00', meta={'albumName':'Album'}) for i,n in enumerate(['A','Missing1','Missing2','B','A (Live)','A'])]
        self.original = {'type':'playList_v2','custom':'retain', 'data':[{'id':'target','name':'mylist','list':self.songs},{'id':'other','name':'other','list':[{'untouched':True}]}]}
        self.source.write_bytes(gzip.compress(json.dumps(self.original).encode()))
        self.source_bytes = self.source.read_bytes()
        db={'version':1,'tracks':{},'duplicates':[[p.key(self.songs[0]),p.key(self.songs[5])]]}
        for pos,char in [(0,'a'),(3,'b'),(4,'c')]:
            db['tracks'][p.key(self.songs[pos])]={'ids':[char*22], 'preferred_id':char*22}
        p.save(self.data/'mappings.json',db)
        p.prepare(A(source=str(self.source),playlist='mylist',run=str(self.run),data=str(self.data)))
        self.snap=self.root/'sorted.json'
        p.save(self.snap,{'tracks':[{'uri':'spotify:track:'+c*22} for c in 'bca'],'expected_count':3,'count_evidence':'fixture has three rows'})
    def restore(self, output=None):
        p.restore(A(run=str(self.run),snapshot=str(self.snap),output=str(output or self.root/'out.lxmc')))
    def test_roundtrip_preserves_versions_and_neighbors(self):
        self.restore()
        _, result, _=p.archive(self.root/'out.lxmc')
        self.assertEqual(result['data'][0]['list'],[self.songs[i] for i in [3,4,0,1,2]])
        self.assertEqual(result['data'][1],self.original['data'][1])
        self.assertEqual(self.source.read_bytes(),self.source_bytes)
        self.assertEqual(len((self.run/'complete.txt').read_text().splitlines()),5)
    def test_unknown_track_rejected(self):
        snap=p.read(self.snap);snap['tracks'][0]['uri']='spotify:track:'+'z'*22;p.save(self.snap,snap)
        with self.assertRaisesRegex(ValueError,'Unknown/ambiguous'):self.restore()
        self.assertFalse((self.root/'out.lxmc').exists())
    def test_truncation_rejected(self):
        snap=p.read(self.snap);snap['tracks'].pop();p.save(self.snap,snap)
        with self.assertRaisesRegex(ValueError,'completeness'):self.restore()
        with self.assertRaisesRegex(ValueError,'Incomplete/mismatched'):
            p.snapshot(A(playlist=None,input=str(self.snap),expected_count=3,count_evidence='fixture',output=str(self.root/'bad.json')))
    def test_no_source_overwrite(self):
        with self.assertRaisesRegex(ValueError,'overwrite'):self.restore(self.source)
        self.assertEqual(self.source.read_bytes(),self.source_bytes)
    def test_ambiguous_mapping_rejected(self):
        db=p.read(self.run/'mappings.json');db['tracks'][p.key(self.songs[4])]['ids']=['b'*22];p.save(self.run/'mappings.json',db)
        with self.assertRaisesRegex(ValueError,'ambiguous'):self.restore()
    def test_metadata_change_invalidates_cache(self):
        changed=copy.deepcopy(self.songs[0]);changed['name']='A (Remix)'
        self.assertNotEqual(p.key(changed),p.key(self.songs[0]))
    def test_csv_reports_failure_without_index_guessing(self):
        f=self.root/'report.csv';f.write_text('title,artist,isFound\nB,Artist,true\nUnknown,Someone,false\nMissing1,Artist,false\n',encoding='utf-8-sig')
        p.reconcile(A(run=str(self.run),csv=str(f)))
        report=p.read(self.run/'failures.json')
        self.assertEqual(report[0]['candidate_original_positions'],[])
        self.assertEqual(report[1]['candidate_original_positions'],[2])

if __name__=='__main__':
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main()
