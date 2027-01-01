from unittest.mock import Mock, patch
import pytest
from acl_factory import growth

def test_navigation_is_idempotent_and_preserves_owner_text():
    pid="PLtest1234567890"
    text="Book and vocabulary\nOwner text\nPrevious lesson: https://youtu.be/abcdefghijk"
    changed=growth.navigation(text,pid,"abcdefghijk","lmnopqrstuv")
    assert "Book and vocabulary\nOwner text" in changed
    assert changed.count("Previous lesson:")==1
    assert changed.count("Next lesson:")==1
    assert growth.navigation(changed,pid,"abcdefghijk","lmnopqrstuv")==changed
    assert "Next lesson:" not in growth.navigation(changed,pid,"abcdefghijk")

def test_reach_is_missing_not_zero():
    assert growth.diagnosis(0,None,None)=="reach_unavailable"
    assert growth.diagnosis(0,{"impressions":0,"ctr":None},None)=="insufficient_impressions"
    assert growth.diagnosis(20,{"impressions":1500,"ctr":1},None)=="review_packaging"

def test_reach_csv_and_channel_filter():
    data=b"date,channel_id,video_id,video_thumbnail_impressions,video_thumbnail_impressions_ctr\n20270101,owner,abcdefghijk,30,4.2\n20270101,other,lmnopqrstuv,10,3\n"
    assert growth.parse_reach(data,"owner")==[dict(video="abcdefghijk",day="2027-01-01",impressions=30,ctr=4.2)]

def test_playlist_reuses_owned_public_list():
    yt=Mock(channel="owner")
    yt.call.return_value={"items":[{"id":"PLtest1234567890","snippet":{"title":growth.playlist_title(1),"channelId":"owner"},"status":{"privacyStatus":"public"}}]}
    guard=Mock()
    assert growth.playlist(yt,{"level":1},guard)=={"playlist_id":"PLtest1234567890"}
    guard.assert_not_called()
    assert yt.call.call_count==1

def test_optional_failure_does_not_escape():
    yt=Mock(report={})
    with patch.object(growth,"request",side_effect=[{"kind":"reach"},RuntimeError()]),patch.object(growth,"reach",side_effect=RuntimeError()):
        growth.tick(yt,Mock(),"lease",Mock())
    assert yt.report["growth22"]["status"]=="deferred"

def test_navigation_does_not_remove_custom_text():
    text="Previous lesson: my own notes\nOwner's text"
    assert text in growth.navigation(text,"PLtest1234567890")

def test_navigation_creates_at_most_one_resource_per_tick():
    video="abcdefghijk"
    public={"id":video,"snippet":{"channelId":"owner","description":"owner text","title":"T","categoryId":"27"},
            "status":{"privacyStatus":"public","uploadStatus":"processed"}}
    p={"id":"PLtest1234567890","snippet":{"title":growth.playlist_title(1),"channelId":"owner"},
       "status":{"privacyStatus":"public"}}
    task={"n":1,"video":video}
    yt=Mock(channel="owner")
    guard=Mock()
    yt.call.side_effect=[{"items":[public]},{"items":[]},p]
    assert growth.organize(yt,task,guard)["status"]=="playlist_created"
    guard.assert_called_once()
    guard.reset_mock()
    yt.call.side_effect=[{"items":[public]},{"items":[p]},{"items":[]},{}]
    assert growth.organize(yt,task,guard)["status"]=="membership_added"
    guard.assert_called_once()
    guard.reset_mock()
    yt.call.side_effect=[{"items":[public]},{"items":[p]},{"items":[{"snippet":{"resourceId":{"videoId":video}}}]},{}]
    assert growth.organize(yt,task,guard)["complete"]
    guard.assert_called_once()
