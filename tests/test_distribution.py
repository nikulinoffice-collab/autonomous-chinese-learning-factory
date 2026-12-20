import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
from acl_factory import distribution as d


class Distribution(unittest.TestCase):
    def test_calendar(self):
        for days in (365,1825,3650):
            t=datetime(2026,1,1,tzinfo=timezone.utc)
            slots=set()
            last=None
            offsets=set()
            for i in range(days):
                s=d.next_slot(t,last)
                self.assertEqual(s.hour,18)
                last=str(s.date())
                slots.add(last)
                offsets.add(s.utcoffset())
                t+=timedelta(days=1)
            self.assertEqual(len(slots),days)
            self.assertEqual(len(offsets),2)

    def test_guard(self):
        yt=Mock()
        with self.assertRaises(d.Stop):
            d.upload(yt,{},Mock(),Mock(side_effect=d.Stop("paused")),b"x",{})
        yt.call.assert_not_called()

    def test_expired(self):
        yt=Mock()
        yt.call.return_value=(404,{},b"")
        with self.assertRaisesRegex(d.Stop,"reconcile"):
            d.upload(yt,{"session":"https://www.googleapis.com/upload/a"},Mock(),Mock(),b"x",{})
        self.assertEqual(yt.call.call_count,1)
        self.assertEqual(yt.call.call_args.args[0],"PUT")

    def test_bad_host(self):
        with self.assertRaises(d.Stop):
            d.upload(Mock(),{"session":"https://invalid.example/upload/a"},Mock(),Mock(),b"x",{})

    def test_lost_ack(self):
        yt=Mock()
        j={}
        yt.call.side_effect=[(200,{"Location":"https://www.googleapis.com/upload/a?id=1"},None),
                             TimeoutError(),(200,{},b'{"id":"abcdefghijk"}')]
        with self.assertRaises(TimeoutError):
            d.upload(yt,j,j.update,Mock(),b"x",{})
        d.upload(yt,j,j.update,Mock(),b"x",{})
        self.assertEqual(j["state"],"processing")
        self.assertEqual(yt.call.call_args.args[2],b"")

    def test_resume(self):
        yt=Mock()
        j={"session":"https://www.googleapis.com/upload/a"}
        yt.call.side_effect=[(308,{"Range":"bytes=0-1"},None),(201,{},b'{"id":"abcdefghijk"}')]
        d.upload(yt,j,j.update,Mock(),b"xyz",{})
        self.assertEqual(yt.call.call_args.args[2],b"z")

    def test_repeated(self):
        rows=[dict(section=str(i),start=i*50,spoken=str(i+100),speaker="zm_yunxi") for i in range(12)]
        t=dict(introduced=[],topic="QA",turns=20)
        snippet,fp=d.metadata(32,t,rows,None,[])
        self.assertIn("00:00",snippet["description"])
        with self.assertRaises(d.Stop):
            d.metadata(62,t,rows,None,[fp])

    def test_processing(self):
        yt=Mock()
        yt.report={"edit":True,"upload":True}
        save=Mock()
        j=dict(video="abcdefghijk",assets=True,state="ready")
        row=dict(n=2,data=j)
        ctx=dict(mode="scheduled",last=None)
        yt.inspect.return_value=dict(status=dict(privacyStatus="private",uploadStatus="failed"))
        with self.assertRaises(d.Stop):
            d.process(yt,row,ctx,save,Mock(),Mock())
        yt.call.assert_not_called()
        yt.inspect.return_value["status"]["uploadStatus"]="processed"
        d.process(yt,row,ctx,j.update,Mock(),Mock())
        self.assertEqual(j["state"],"scheduled")
        yt.inspect.return_value["status"]["privacyStatus"]="public"
        d.process(yt,row,ctx,j.update,Mock(),Mock())
        self.assertEqual(j["state"],"published")

    @patch.object(d.YouTube,"call",return_value={"items":[{"id":"other"}]})
    @patch.object(d,"google",return_value={"access_token":"dummy"})
    @patch.dict(d.os.environ,YOUTUBE_CLIENT_ID="test",YOUTUBE_CLIENT_SECRET="test")
    def test_wrong_channel(self,*_):
        with self.assertRaisesRegex(d.Stop,"channel"):
            d.YouTube("expected","mock")

    def test_corrupt_backup(self):
        with self.assertRaisesRegex(d.Stop,"backup_checksum"):
            d.check_backup({"checksum":"bad"})

    def test_bad_chapters(self):
        with self.assertRaisesRegex(d.Stop,"chapters"):
            d.metadata(2,{},[],None,[])

    def test_missing_permission(self):
        yt=Mock()
        yt.report={"edit":False,"upload":True}
        with self.assertRaisesRegex(d.Stop,"permission"):
            d.process(yt,{"n":1,"data":{}},{"mode":"scheduled"},Mock(),Mock(),Mock())
        yt.call.assert_not_called()

    @patch.dict(d.os.environ,YOUTUBE_CHANNEL_ID="test")
    @patch.object(d,"request",return_value={"busy":True})
    def test_concurrent(self,rpc):
        d.tick(Mock())
        rpc.assert_called_once()

    @patch.dict(d.os.environ,YOUTUBE_CHANNEL_ID="test")
    @patch.object(d,"request",side_effect=[{"lease":"x","refresh":"sensitive"},{}])
    @patch.object(d,"YouTube",side_effect=ValueError("sensitive"))
    def test_secret_redaction(self,client,rpc):
        d.tick(Mock())
        self.assertNotIn("sensitive",str(rpc.call_args))
        self.assertEqual(rpc.call_args.kwargs["failure"],"ValueError")

    def test_visibility(self):
        yt=Mock()
        yt.report={"upload":True,"edit":True}
        yt.inspect.return_value={"status":{"uploadStatus":"processed","privacyStatus":"unlisted"}}
        with self.assertRaisesRegex(d.Stop,"visibility"):
            d.process(yt,dict(n=2,data=dict(video="x",assets=True)),dict(mode="scheduled"),Mock(),Mock(),Mock())

    def test_late(self):
        now=datetime(2026,12,1,17,50,tzinfo=d.NY)
        self.assertEqual(d.next_slot(now).day,2)

    def test_authorized_absence(self):
        from acl_factory.recovery import reconcile_retired
        from datetime import date
        history=[{"day":"2026-12-01"},{"day":"2026-12-02"}]
        items=[("01.zip",date(2026,12,1))]
        self.assertEqual(reconcile_retired(items,history,[2])[-1][0],"02.zip")
        self.assertEqual(reconcile_retired(items,history,[]),items)
        for ids in ([2,2],[1],[0],[3]):
            with self.assertRaises(ValueError):
                reconcile_retired(items,history,ids)
