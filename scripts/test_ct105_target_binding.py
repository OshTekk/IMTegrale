"""Read-only binding tests; use only fictitious future probes, never reach CT105."""
from dataclasses import replace
import unittest

from ct105_target_binding import (
    BindingRefusal,
    Edge,
    Source,
    SystemUnit,
    bind,
    parse_show,
)

S = "39b9e2e710c3e89f565c98ef60581f2b521bce44"
E = "1203fa79e312f6da3906430eec75d89fa90d59e1bef7e7544c27a5c135ea325f"
WEB = "botnote-web.service"
SCHED = "botnote-scheduler.service"
CAL = "botnote-job-worker@calendar.service"
OUT = "botnote-job-worker@outbox.service"
SYNC = "botnote-sync-worker.service"
BKP = "botnote-backup.timer"
OPS = "botnote-operations-check.timer"
BKP_JOB = "botnote-backup.service"
OPS_JOB = "botnote-operations-check.service"
LEGACY = "botnote-worker.service"
LEGACY_TIMER = "botnote-worker.timer"
SOCKET = "botnote-web.socket"

def one(index, state, *, trigger=(), needs=()):
    return SystemUnit("loaded",state,(f"{index:064x}",),needs,trigger)

def fixtures():
    src=Source("CT105","boot-fixture",S,"0029","a"*64,"b"*64,"c"*64,{
        WEB:one(1,"active",needs=("postgresql.service",)),
        SCHED:one(2,"active"), CAL:one(3,"active"), OUT:one(4,"active"), SYNC:one(5,"active"),
        BKP:one(6,"active",trigger=(BKP_JOB,)), OPS:one(7,"active",trigger=(OPS_JOB,)),
        BKP_JOB:one(8,"failed"), OPS_JOB:one(9,"failed"), LEGACY:one(10,"inactive"),
        LEGACY_TIMER:one(11,"inactive",trigger=(LEGACY,)),
        SOCKET:SystemUnit("not-found","inactive",(),(),()),
    }, {"postgresql.service":"active"})
    edge=Edge("front-fixture","front-boot",E,"1"*64,"2"*64,True)
    return src,edge

class BindingTests(unittest.TestCase):
    def pair(self):
        return fixtures()

    def change(self,src,name,**changes):
        return replace(src,units={**src.units,name:replace(src.units[name],**changes)})

    def test_full_fixture_returns_exact_plan(self):
        s,e=self.pair()
        plan=bind(s,s,e,e)
        self.assertEqual(plan.stop_order[:2],(BKP,OPS))
        self.assertEqual(plan.restore_order[-1],WEB)
        self.assertEqual(set(plan.restore_order),{WEB,SCHED,CAL,OUT,SYNC})
        self.assertEqual(plan.timer_trigger,((BKP,BKP_JOB),(OPS,OPS_JOB)))
        self.assertEqual(len(plan.source_identity),64)
        self.assertFalse(plan.admission_authority)

    def test_prefix_only_never_substitutes_for_exact_configuration(self):
        s,e=self.pair()
        prior=self.change(s,WEB,fragments=(s.units[WEB].fragments[0][:16],))
        with self.assertRaisesRegex(BindingRefusal,"UNIT_FINGERPRINT"):
            bind(prior,prior,e,e)

    def test_fragment_change_refuses(self):
        s,e=self.pair()
        with self.assertRaisesRegex(BindingRefusal,"SOURCE_DRIFT"):
            bind(s,self.change(s,WEB,fragments=("d"*64,)),e,e)

    def test_boot_or_runtime_change_refuses(self):
        s,e=self.pair()
        for patch in ({"boot":"new-boot"},{"runtime":"f"*64},{"revision":"0033"}):
            with self.subTest(patch=patch), self.assertRaisesRegex(BindingRefusal,"SOURCE_DRIFT"):
                bind(s,replace(s,**patch),e,e)

    def test_unknown_unit_is_not_inferred_inactive(self):
        s,e=self.pair()
        unknown=replace(s,units={**s.units,"botnote-unseen.timer":one(15,"inactive")})
        with self.assertRaisesRegex(BindingRefusal,"SOURCE_INVENTORY"):
            bind(unknown,unknown,e,e)

    def test_missing_unit_is_not_found_only_where_attested(self):
        s,e=self.pair()
        unknown=self.change(s,SYNC,load="not-found",fragments=())
        with self.assertRaisesRegex(BindingRefusal,"UNIT_TOPOLOGY"):
            bind(unknown,unknown,e,e)

    def test_missing_dependency_observation_is_not_safe(self):
        s,e=self.pair(); unknown=replace(s,dependencies={})
        with self.assertRaisesRegex(BindingRefusal,"UNPROVEN_DEPENDENCY"):
            bind(unknown,unknown,e,e)

    def test_effectful_inactive_dependency_not_started(self):
        s,e=self.pair()
        unknown=self.change(s,WEB,needs=(LEGACY,))
        with self.assertRaisesRegex(BindingRefusal,"UNPROVEN_DEPENDENCY"):
            bind(unknown,unknown,e,e)

    def test_timer_map_is_exact(self):
        s,e=self.pair()
        changed=self.change(s,BKP,triggers=(LEGACY,))
        with self.assertRaisesRegex(BindingRefusal,"UNAPPROVED_TIMER_TRIGGER"):
            bind(changed,changed,e,e)

    def test_web_socket_if_present_needs_new_scope(self):
        s,e=self.pair()
        changed=self.change(s,SOCKET,load="loaded",fragments=("e"*64,))
        with self.assertRaisesRegex(BindingRefusal,"UNIT_TOPOLOGY"):
            bind(changed,changed,e,e)

    def test_edge_must_pin_active_identity_neighbor_and_file(self):
        s,e=self.pair()
        for patch in ({"site_bytes":"d"*64},{"live_graph":""},{"neighbor_ready":False},{"neighbor_bytes":"f"*64}):
            with self.subTest(patch=patch), self.assertRaises(BindingRefusal):
                bind(s,s,e,replace(e,**patch))

    def test_placeholder_receipts_are_not_valid(self):
        s,e=self.pair()
        for selected in (replace(e,live_graph=""),replace(e,neighbor_ready=False)):
            with self.subTest(selected=selected), self.assertRaisesRegex(BindingRefusal,"FRONT_UNPROVEN"):
                bind(s,s,selected,selected)

    def test_parse_systemd_uses_exact_keys_and_rejects_repeated(self):
        text = ("Id=botnote-web.service\nLoadState=loaded\nActiveState=active\n"
                "FragmentPath=/etc/systemd/system/botnote-web.service\n"
                "DropInPaths=\nRequires=postgresql.service\nWants=\nBindsTo=\nRequisite=\n"
                "Upholds=\nTriggers=\nTriggeredBy=\n")
        seen=parse_show(WEB,text,lambda _: "a"*64)
        self.assertEqual(seen.fragments,("a"*64,))
        self.assertEqual(seen.needs,("postgresql.service",))
        with self.assertRaisesRegex(BindingRefusal,"PROPERTIES"):
            parse_show(WEB,text+"ActiveState=inactive\n",lambda _: "b"*64)

    def test_parse_rejects_file_path_outside_systemd(self):
        tv = ("Id=botnote-web.service\nLoadState=loaded\nActiveState=active\n"
              "FragmentPath=/etc/../private/unrelated\n"
              "DropInPaths=\nRequires=\nWants=\nBindsTo=\nRequisite=\n"
              "Upholds=\nTriggers=\nTriggeredBy=\n")
        with self.assertRaisesRegex(BindingRefusal,"FILE_SCOPE"):
            parse_show(WEB,tv,lambda _: self.fail("unexpected file read"))

    def test_parse_rejects_unexpected_trigger_by(self):
        tv = ("Id=botnote-web.service\nLoadState=loaded\nActiveState=active\n"
              "FragmentPath=/etc/systemd/system/botnote-web.service\n"
              "DropInPaths=\nRequires=\nWants=\nBindsTo=\nRequisite=\n"
              "Upholds=\nTriggers=\nTriggeredBy=unrelated.timer\n")
        with self.assertRaisesRegex(BindingRefusal,"UNAPPROVED_ACTIVATOR"):
            parse_show(WEB,tv,lambda _: "g"*64)
