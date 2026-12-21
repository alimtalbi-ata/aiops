import unittest
from verify_v3_ci_checkout import verify


class CheckoutBinding(unittest.TestCase):
    def test_exact_parents(self):
        env={"GITHUB_SHA":"c"*40,"GITHUB_EVENT_NAME":"pull_request"}
        event={"pull_request":{"base":{"sha":"a"*40},"head":{"sha":"b"*40}}}
        commit="tree "+"d"*40+"\nparent "+"a"*40+"\nparent "+"b"*40+"\n\nmessage"
        self.assertEqual(verify(env,commit,event)["parents"],["a"*40,"b"*40])
        for bad in (commit.replace("a"*40,"e"*40),commit.replace("b"*40,"f"*40),
                    commit.replace("parent "+"a"*40+"\n",""),
                    commit.replace("parent "+"a"*40+"\nparent "+"b"*40,"parent "+"b"*40+"\nparent "+"a"*40)):
            with self.assertRaises(ValueError):verify(env,bad,event)
    def test_advanced_base_requires_proven_ancestry(self):
        env={"GITHUB_SHA":"c"*40,"GITHUB_EVENT_NAME":"pull_request"}
        event={"pull_request":{"base":{"sha":"a"*40},"head":{"sha":"b"*40}}}
        commit="tree "+"d"*40+"\nparent "+"e"*40+"\nparent "+"b"*40+"\n\nmessage"
        self.assertEqual(verify(env,commit,event,lambda base,parent: base=="a"*40 and parent=="e"*40)["parents"][0],"e"*40)
        for ancestor in (None,lambda base,parent: False):
            with self.assertRaises(ValueError): verify(env,commit,event,ancestor)
        with self.assertRaises(ValueError):
            verify(env,commit.replace("parent "+"b"*40,"parent "+"f"*40),event,lambda a,b: True)

    def test_push(self):
        env={"GITHUB_SHA":"c"*40,"GITHUB_EVENT_NAME":"push"}
        self.assertEqual(verify(env,"tree "+"d"*40+"\nparent "+"a"*40,{})["parents"],["a"*40])


if __name__=="__main__":unittest.main()
