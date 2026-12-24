import unittest
from demo_project_inventory import EXPECTED, verify_project


def rows(project):
    return [{"Id":f"{project}-{service}-{i}",
             "Config":{"Labels":{"com.docker.compose.project":project,
                                 "com.docker.compose.service":service}},
             "State":{"Running":True}}
            for service,n in EXPECTED[project].items() for i in range(n)]


class ProjectInventoryTests(unittest.TestCase):
    def test_exact_persistent_topology(self):
        for project, n in (("aiops-demo-lab",2),("aiops-demo-novashop",10)):
            self.assertEqual(sum(verify_project(project, rows(project), {"enterprise"}).values()),n)

    def test_missing_api_and_unexpected_observer_rejected(self):
        p="aiops-demo-novashop"
        with self.assertRaisesRegex(ValueError,"service/replica"):
            verify_project(p,rows(p)[1:],set())
        p="aiops-demo-lab"
        entries=rows(p)
        entries.append({"Id":"observer", "Config":{"Labels":{"com.docker.compose.project":p,
                          "com.docker.compose.service":"storage-observer"}},"State":{"Running":True}})
        with self.assertRaisesRegex(ValueError,"service/replica"):
            verify_project(p,entries,set())

    def test_enterprise_identity_and_foreign_project_rejected(self):
        p="aiops-demo-lab"
        entries=rows(p)
        with self.assertRaisesRegex(ValueError,"foreign"):
            verify_project(p,entries,{entries[0]["Id"]})
        entries[0]["Config"]["Labels"]["com.docker.compose.project"]="enterprise"
        with self.assertRaisesRegex(ValueError,"foreign"):
            verify_project(p,entries,set())


if __name__=="__main__":
    unittest.main()
