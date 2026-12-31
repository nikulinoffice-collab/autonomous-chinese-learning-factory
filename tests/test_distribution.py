import io
import json
import re
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
from acl_factory import distribution as d

REAL=d.YouTube


def bare(failure):
    """Without the date that repeats the alert once a day."""
    return failure and re.sub(r"_\d\d-\d\d$","",failure)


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
        yt.inspect.return_value=dict(status=dict(privacyStatus="private",uploadStatus="failed"),
                                          snippet=dict(description=d.BOOK))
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

    def test_public_title_format(self):
        rows = [dict(section=str(i), start=i*50, spoken=str(i+100),
                     speaker="zm_yunxi") for i in range(12)]
        for n in range(1, 1751):
            with self.subTest(n=n):
                topic = "How to Greet New People" if n == 1 else "Review"
                teaching = dict(introduced=[], topic=topic, turns=20)
                snippet, _ = d.metadata(n, teaching, rows, None, [])
                label = " | HSK 1 (3.0)" if n <= 105 else ""
                self.assertEqual(snippet["title"], f"{topic}{label} | Mandarin Minutes #{n}")
                self.assertLessEqual(len(snippet["title"]), 100)

    def test_book_link_is_under_every_hsk_1_video_and_no_other(self):
        rows = [dict(section=str(i), start=i*50, spoken=str(i+100),
                     speaker="zm_yunxi") for i in range(12)]
        teaching = dict(introduced=[], topic="QA", turns=20)
        link = "https://www.eduteca.it/downloads/hsk-1-in-15-weeks-chinese-course-for-beginners-with-audio-workbook-and-5-practice-exams/"
        for n in range(1, 1752):
            text = d.metadata(n, teaching, rows, None, [])[0]["description"]
            self.assertEqual(text.count(link), int(n <= 105), n)
            self.assertNotIn("payhip", text)
            for detail in d.BOOK.splitlines()[1:]:
                self.assertEqual(text.count(detail), int(n <= 105), (n, detail))
            self.assertEqual(d.with_book(n,text),text)

    def test_description_includes_actual_vocabulary_and_level(self):
        rows = [dict(section=f"Chapter {i}", start=i*50, spoken=str(i+100),
                     speaker="zm_yunxi") for i in range(12)]
        teaching = dict(introduced=[["你", "nǐ", "you"]], topic="Greetings", turns=49)
        for n, level in ((1,1),(105,1),(106,2),(182,2),(183,3),(322,3),
                         (323,4),(623,4),(624,5),(1148,5),(1149,6),(1750,6)):
            snippet, _ = d.metadata(n, teaching, rows, "abcdefghijk" if n>1 else None, [])
            desc = snippet["description"]
            self.assertIn(f"HSK {level} (3.0) lesson {n}",desc)
            self.assertIn("你 — nǐ — you",desc)
            self.assertIn("49 guided speaking turns",desc)
            self.assertIn("00:00 Chapter 0",desc)
            self.assertIn("09:10 Chapter 11",desc)
            self.assertIn(f"#HSK{level}",desc)
            self.assertIn(f"HSK {level} (3.0)",snippet["tags"])
            self.assertEqual("Previous lesson:" in desc,n>1)
            self.assertEqual("for beginners" in desc,level==1)
            self.assertLessEqual(len(desc.encode()),5000)
            self.assertLessEqual(sum(len(x)+3 for x in snippet["tags"]),500)

    def test_book_block_keeps_the_owner_text_and_never_duplicates(self):
        original = "Intro\nOwner's custom text"
        added = d.with_book(1,original)
        self.assertEqual(added,"Intro\n"+d.BOOK+"\nOwner's custom text")
        self.assertEqual(d.with_book(1,added),added)
        self.assertEqual(d.with_book(106,added),original)

    def uploaded(self, n, state, privacy, description):
        """A video that went to YouTube earlier, and what one tick does with it."""
        yt=Mock()
        yt.report={"edit":True,"upload":True}
        at=datetime.now(timezone.utc)+timedelta(hours=3 if privacy=="private" else -1)
        snippet=dict(channelId="c",title="Mine",description=description,categoryId="27",tags=["a"],
                     defaultLanguage="en",defaultAudioLanguage="en-US",publishedAt="x",thumbnails={},localized={})
        status=dict(privacyStatus=privacy,uploadStatus="processed")
        if privacy=="private":
            status["publishAt"]=at.isoformat()
        yt.inspect.return_value=dict(status=status,snippet=snippet)
        j=dict(video="abcdefghijk",assets=True,state=state,slot=str(at.date()),at=at.isoformat())
        return yt, j, lambda guard=None: d.process(yt,dict(n=n,data=j),dict(mode="scheduled",last=None),j.update,guard or Mock(),Mock())

    def test_uploaded_hsk_1_video_gets_the_book_link_once(self):
        for state, privacy, after in (("scheduled","private","scheduled"),("scheduled","public","published")):
            with self.subTest(privacy=privacy):
                yt,j,run=self.uploaded(1,state,privacy,"First line\nSecond line")
                run()
                method,path,body=yt.call.call_args.args
                self.assertEqual((method,path),("PUT","/youtube/v3/videos?part=snippet"))
                self.assertEqual(body,dict(id="abcdefghijk",snippet=dict(
                    title="Mine",description="First line\n"+d.BOOK+"\nSecond line",categoryId="27",tags=["a"],
                    defaultLanguage="en",defaultAudioLanguage="en-US")))
                self.assertEqual(j["state"],after)
                yt.inspect.return_value["snippet"]["description"]=body["snippet"]["description"]
                j["state"]=state
                run()
                self.assertEqual(yt.call.call_count,1)

    def test_the_old_shop_leaves_an_uploaded_description(self):
        old="The book for these lessons, HSK 1 in 15 Weeks: https://payhip.com/b/GPVmp"
        for text in ("First line\n"+old+"\nSecond line", "First line\n"+d.BOOK+"\n"+old+"\nSecond line"):
            self.assertEqual(d.with_book(1,text),"First line\n"+d.BOOK+"\nSecond line")
        self.assertEqual(d.with_book(106,"First line\nSecond line"),"First line\nSecond line")

    def test_other_levels_keep_their_description(self):
        yt,_,run=self.uploaded(106,"scheduled","private","First line")
        run()
        yt.call.assert_not_called()

    def test_refused_link_does_not_stop_the_release(self):
        yt,j,run=self.uploaded(1,"scheduled","public","First line")
        yt.call.side_effect=d.Stop("google_403")
        run()
        self.assertEqual(j["state"],"published")
        self.assertEqual(yt.report["book_error"],"google_403")

    def test_pause_also_stops_the_link(self):
        yt,_,run=self.uploaded(1,"scheduled","private","First line")
        with self.assertRaisesRegex(d.Stop,"paused"):
            run(Mock(side_effect=d.Stop("paused")))
        yt.call.assert_not_called()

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
        self.assertRegex(rpc.call_args.kwargs["failure"],r"^ValueError_\d\d-\d\d$")

    def test_visibility(self):
        yt=Mock()
        yt.report={"upload":True,"edit":True}
        yt.inspect.return_value={"snippet": {"description": d.BOOK}, "status":{"uploadStatus":"processed","privacyStatus":"unlisted"}}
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


class Queue(unittest.TestCase):
    """tick() with a fake database that keeps the outbox row, and a fake YouTube."""

    def setUp(self):
        self.calls=[]
        self.yt=Mock(report={"upload":True,"edit":True})
        self.yt.inspect.return_value={"snippet": {"description": d.BOOK}, "status":{"uploadStatus":"processed","privacyStatus":"private"}}
        self.row=dict(n=7,sha="x",changed=datetime.now(timezone.utc).isoformat(),
                      data=dict(video="abcdefghijk",assets=True,state="ready"))
        self.audit=None
        for p in (patch.object(d,"request",self.rpc),
                  patch.object(d,"YouTube",return_value=self.yt),
                  patch.object(d,"check_backup"),
                  patch.dict(d.os.environ,YOUTUBE_CHANNEL_ID="test",MM_RIGHTS_CLEARED="true")):
            p.start()
            self.addCleanup(p.stop)

    def rpc(self,store,op,**kw):
        self.calls.append((op,kw))
        if op=="yt_claim":
            return dict(lease="L",mode="scheduled",refresh="r",job=self.row,last=(self.row["data"] or {}).get("slot"),
                        previous=None,prior=[],audit=self.audit)
        return {} if op=="restore_start" else {"ok":True}

    def tick(self):
        self.calls.clear()
        d.tick(Mock())
        return bare(self.calls[-1][1].get("failure"))

    def hours(self,n):
        return (datetime.now(timezone.utc)+timedelta(hours=n)).isoformat()

    def test_deleted_old_release_does_not_block(self):
        self.audit=dict(n=1,video="old",backup={})
        good=self.yt.inspect.return_value
        self.yt.inspect.side_effect=lambda v: good if v!="old" else (_ for _ in ()).throw(d.Stop("video_identity"))
        self.assertIsNone(self.tick())
        self.assertEqual(self.row["data"]["state"],"scheduled")
        self.assertEqual(self.yt.report["retention_hold"],1)
        self.assertNotIn("public_check",[op for op,_ in self.calls])

    def test_rejected_lesson_is_held(self):
        self.yt.inspect.return_value["status"]["uploadStatus"]="rejected"
        self.assertEqual(self.tick(),"held_7_processing_failed")
        self.assertEqual(self.row["data"]["state"],"held")
        self.assertEqual(self.row["data"]["video"],"abcdefghijk")

    def test_account_faults_do_not_hold(self):
        for fault in (d.Stop("google_403"),d.Stop("google_400"),OSError()):
            self.row["data"].update(state="ready",slot=None)
            self.yt.call.side_effect=fault
            self.assertIn(self.tick(),("google_403","google_400","OSError"))
            self.assertEqual(self.row["data"]["state"],"scheduling")

    def test_empty_queue_is_not_an_error(self):
        """Postgres returns a row of nulls when nothing is ready."""
        self.row=dict(n=None,sha=None,data=None,changed=None,state=None)
        with patch.object(d,"process") as process:
            self.assertIsNone(self.tick())
        process.assert_not_called()

    def refused(self,reason,status=400):
        self.yt.report["refusal"]=["POST","/thumbnails",status,reason]
        self.yt.call.side_effect=d.Stop(f"google_{status}")
        self.row["data"].update(assets=None,snippet={})
        blob=io.BytesIO()
        with zipfile.ZipFile(blob,"w") as z:
            z.writestr("run.json",'{"release":13}')
            for name in ("teaching.json","script.json"):
                z.writestr(name,"{}")
            z.writestr("cover.png",b"\x89PNG"+bytes(12)+(1280).to_bytes(4,"big"))
            z.writestr("lesson.srt","1")
        self.row["sha"]=d.digest(blob.getvalue())
        store=Mock()
        store.request.return_value=blob.getvalue()
        out=[]
        with patch.object(d,"validate"),patch.object(d,"metadata",return_value=({},[])):
            for _ in range(d.ASSET_TRIES):
                self.calls.clear()
                d.tick(store)
                out.append(bare(self.calls[-1][1].get("failure")))
        return out

    def test_refused_cover_steps_aside_after_four_tries(self):
        self.assertEqual(self.refused("invalidImage"),["google_400"]*3+["held_7_assets"])
        self.assertEqual(self.row["data"]["state"],"held")
        self.assertIsNone(self.row["data"]["assets"])

    def test_channel_refusal_stops_the_queue_and_keeps_the_lesson(self):
        self.assertEqual(self.refused("forbidden",403),["google_403"]*4)
        self.assertNotEqual(self.row["data"]["state"],"held")
        self.assertNotIn("asset_tries",self.row["data"])

    def test_lasting_fault_is_reported_once_a_day(self):
        self.yt.call.side_effect=None
        seen=[]
        for day in (1,1,2):
            with patch.object(d.time,"gmtime",return_value=(2026,12,day,0,0,0,0,0,0)):
                self.refused("forbidden",403)
                seen.append(self.calls[-1][1]["failure"])
        self.assertEqual(seen,["google_403_12-01","google_403_12-01","google_403_12-02"])

    def start_upload(self,status,reason):
        """The real request code against a fake Google, so the reason is really recorded."""
        yt=object.__new__(REAL)
        yt.access,yt.report="x",{}
        answer=Mock(status=status,headers={})
        answer.read.return_value=json.dumps({"error":{"message":"private","errors":[{"reason":reason}]}}).encode()
        with patch.object(d,"HTTPSConnection") as conn,self.assertRaises(d.Stop) as caught:
            conn.return_value.getresponse.return_value=answer
            d.upload(yt,{},Mock(),Mock(),b"video",{})
        self.assertEqual(yt.report["refusal"][2:],[status,reason])
        return str(caught.exception)

    def test_refused_upload_says_why(self):
        self.assertEqual(self.start_upload(400,"invalidTitle"),"metadata")
        self.assertIn("metadata",d.HOLD)
        for status,reason in ((400,"uploadLimitExceeded"),(403,"quotaExceeded"),(403,"forbidden")):
            self.assertEqual(self.start_upload(status,reason),f"session_{status}")
            self.assertNotIn(f"session_{status}",d.HOLD)

    def test_failed_request_records_the_reason(self):
        yt=object.__new__(REAL)
        yt.access,yt.report="x",{}
        answer=Mock(status=403)
        answer.read.return_value=b'{"error":{"errors":[{"reason":"forbidden"}]}}'
        with patch.object(d,"HTTPSConnection") as conn,self.assertRaises(d.Stop):
            conn.return_value.getresponse.return_value=answer
            yt.call("POST","/upload/youtube/v3/thumbnails/set?videoId=1")
        self.assertEqual(yt.report["refusal"],["POST","/upload/youtube/v3/thumbnails/set",403,"forbidden"])

    def test_daily_quota_never_holds_a_lesson(self):
        self.assertEqual(self.refused("quotaExceeded",403),["google_403"]*4)
        self.assertNotEqual(self.row["data"]["state"],"held")

    def test_refusal_keeps_only_the_reason(self):
        body=lambda r: json.dumps({"error":{"message":"private text","errors":[{"reason":r}]}}).encode()
        self.assertEqual(d.refusal(body("quotaExceeded")),"quotaExceeded")
        for data in (b"",b"<html>",body("two words"),b"[]",b'{"error":{"errors":[]}}'):
            self.assertIsNone(d.refusal(data))

    def test_late_slot_is_replaced(self):
        self.yt.call.side_effect=OSError()
        self.assertEqual(self.tick(),"OSError")
        self.row["data"]["at"]=self.hours(-30)
        self.yt.call.side_effect=None
        self.assertIsNone(self.tick())
        self.assertEqual(self.row["data"]["state"],"scheduled")
        self.assertGreater(datetime.fromisoformat(self.row["data"]["at"]),datetime.now(timezone.utc))
        self.assertEqual(self.yt.call.call_args.args[2]["status"]["publishAt"],self.row["data"]["at"])

    def test_scheduled_video_not_public(self):
        self.row["data"].update(state="scheduled",slot="2026-12-01",at=self.hours(-1))
        self.assertIsNone(self.tick())
        self.assertEqual(self.row["data"]["state"],"scheduled")
        self.row["data"]["at"]=self.hours(-7)
        self.assertEqual(self.tick(),"held_7_missed_slot")
        self.row["data"].update(state="scheduled",at=self.hours(5))
        self.assertEqual(self.tick(),"held_7_schedule_removed")
        self.yt.call.assert_not_called()


class Insights(unittest.TestCase):
    def test_network_fault_is_reported(self):
        yt=d.YouTube.__new__(d.YouTube)
        yt.scopes={d.ANALYTICS}
        yt.report={}
        for fault in (TimeoutError(),ValueError(),d.Stop("google_500")):
            with patch.object(yt,"call",side_effect=fault):
                yt.insights()
            self.assertEqual(yt.report["analysis_error"],str(fault) or type(fault).__name__)


def test_book_link_normalization_is_idempotent_for_restored_descriptions():
    from acl_factory import distribution as d

    old = "Practice Chinese.\n" + d.BOOK + "\nhttps://" + d.OLD_SHOP + "\n" + d.BOOK + "\nChapter 1"
    result = d.with_book(1, old)
    assert result == "Practice Chinese.\n" + d.BOOK + "\nChapter 1"
    assert d.with_book(1, result) == result
    assert d.with_book(106, old) == "Practice Chinese.\nChapter 1"
    assert d.with_book(1, "https://" + d.OLD_SHOP) == d.BOOK
    assert d.with_book(1, d.BOOK) == d.BOOK
    assert d.with_book(1, "") == d.BOOK
    assert d.with_book(1, "\n" + d.BOOK) == d.BOOK
