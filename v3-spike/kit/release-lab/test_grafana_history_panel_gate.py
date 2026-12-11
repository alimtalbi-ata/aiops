"""Check the embedded browser gate without replacing the real capture path."""
import ast
from pathlib import Path
import textwrap
import time
import unittest

SOURCE=Path(__file__).with_name("full-enterprise-retained-observability.py")


class HistoryPanels(unittest.TestCase):
    def test_each_of_four_panels_must_have_a_rendered_chart(self):
        tree=ast.parse(SOURCE.read_text())
        capture=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=="capture")
        script=next(ast.literal_eval(x.value) for x in capture.body if isinstance(x,ast.Assign)
                    and any(isinstance(t,ast.Name) and t.id=="script" for t in x.targets))
        start=script.index('        phase("HISTORY_DOM")')
        end=script.index('    phase("SCREENSHOT")',start)
        check=compile(textwrap.dedent(script[start:end]),"native-history-gate","exec")
        ast.parse(script)
        panels=[{"id":i,"title":str(i),"type":"timeseries"} for i in range(7,11)]
        for hidden in (None,7,8,9,10):
            with self.subTest(missing=hidden):
                states=[]
                phases=[]
                class Item:
                    def __init__(self,id,kind="title"):
                        self.id=id
                        self.kind=kind
                        self.first=self
                    def scroll_into_view_if_needed(self,**_): pass
                    def count(self): return 1
                    def locator(self,value):
                        return Item(self.id,"chart" if value=="canvas" else "tile")
                    def get_by_text(self,text,**_):
                        self.requested=text
                        return self
                    def all(self):
                        if self.requested=="No data" and self.id==hidden:
                            return [Item(self.id,"empty")]
                        return []
                    def wait_for(self,*,state,timeout):
                        if self.kind=="chart":
                            states.append(self.id)
                        if self.kind=="empty" and state=="hidden":
                            raise TimeoutError("visible empty panel")
                class Page:
                    def get_by_text(self,text,**_): return Item(int(text))
                    def evaluate(self,_): phases.append("back-to-top")
                env={"page":Page(),"time":time,"phase":phases.append,
                     "document":{"dashboard":{"panels":panels}}}
                if hidden is None:
                    exec(check,env)
                    self.assertEqual(states,[7,8,9,10])
                    self.assertEqual(phases[-1],"back-to-top")
                else:
                    with self.assertRaises(TimeoutError): exec(check,env)
                    self.assertEqual(states[-1],hidden)
                    self.assertNotIn("back-to-top",phases)
