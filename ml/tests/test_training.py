"""Synthetic data exclusively. No real model or held-out recordings."""
import numpy as np
import pytest

from courtlab_data.dataset import write
from courtlab_training import dataset as ds, inference, __main__ as cli
from courtlab_training.evaluation import basic, aggregate, interval
from courtlab_training.folds import folds
from courtlab_training.models import SCHEMA, VIEWS, GRIDS, select_numeric, pipeline
from courtlab_training.selection import choose


@pytest.fixture
def data():
    y = np.repeat(np.arange(20)%2,2)
    X = np.random.default_rng(42).normal(size=(40,44))
    X[:,3] += 3*y
    X[0,2] = np.inf
    return ds.Batch(X,y,np.repeat(np.arange(20),2),np.tile(["foreflat","foreopen"],20))


def test_loader(tmp_path,data):
    rows = []
    for i,code in enumerate(data.y):
        rows.append(dict(recording_id=str(i),participant=str(i//2),original_label=data.styles[i],
                         expertise=["beginner","expert"][code],checksum=str(i)))
        np.savez(tmp_path/f"{i}.npz",features=data.X[i],feature_mask=np.isfinite(data.X[i]),checksum=str(i))
    for name,arr in (("X",data.X),("y",data.y),("feature_mask",np.isfinite(data.X))):
        np.save(tmp_path/f"{name}_train.npy",arr)
    assert ds.load_part("train",rows,tmp_path).X.shape == (40,44)
    rows[0]["checksum"] = "other"
    with pytest.raises(ValueError,match="source"):
        ds.load_part("train",rows,tmp_path)


def test_bad_inputs(data):
    with pytest.raises(ValueError,match="shape"):
        ds.check_arrays(data.X[:,:43],data.y,np.isfinite(data.X),[])
    with pytest.raises(ValueError,match="labels"):
        ds.check_arrays(data.X,data.y+1,np.isfinite(data.X),[dict(expertise="expert")]*40)
    with pytest.raises(ValueError,match="mask"):
        ds.check_arrays(data.X,data.y,np.ones_like(data.X,bool),[{}]*40)


@pytest.mark.parametrize("names",[SCHEMA[:-1],SCHEMA[::-1],SCHEMA+["expertise"]])
def test_schema(names,tmp_path):
    with pytest.raises(ValueError):
        ds.validate_schema(names,ds.TARGET)
    with pytest.raises(ValueError):
        inference.predict(np.ones(44),names,tmp_path)


def test_views(data):
    assert list(map(len,VIEWS.values())) == [42,44,2]
    assert not set(VIEWS["movement"]) & {"duration_s","coverage","recording_id","participant","expertise"}
    assert np.isnan(select_numeric(data.X,VIEWS["movement"])[0,0])
    np.testing.assert_array_equal(select_numeric(data.X,VIEWS["conditions"]),data.X[:,:2])


def test_grouped_folds(data):
    splits,report = folds(data)
    assert report == folds(data)[1]
    assert len(splits) == 5
    for fit,valid in splits:
        assert not set(data.groups[fit]) & set(data.groups[valid])
        assert set(data.y[valid]) == {0,1}
    data.groups[2] = 0
    with pytest.raises(ValueError):
        folds(data)


def test_selection():
    def row(family,view,score):
        return dict(family=family,view=view,mean=score,std=.02,validation={"recording":{"macro_f1":score}})
    assert choose([row("svc","conditions",1),row("extra","all",1),row("logistic","movement",.70),
                   row("forest","movement",.708)])["family"] == "logistic"


def test_metrics():
    y = np.array([0,0,0,1,1])
    pred = np.array([0,1,1,1,1])
    m = basic(y,pred)
    assert m["confusion"] == [[1,2],[0,2]]
    assert m["macro_f1"] == pytest.approx((.5+2/3)/2)
    assert m["accuracy"] == .6
    assert m["recall"] == [1/3,1]
    assert interval(y,pred,np.arange(5))["draws"] > 0


def test_aggregation():
    y,pred,_ = aggregate(np.array([0,0,1,1]),np.array([.1,.7,.6,.4]),np.array([1,1,2,2]),.5)
    assert y.tolist() == pred.tolist() == [0,1]


def test_missing_and_invalid_model(tmp_path):
    with pytest.raises(FileNotFoundError):
        inference.load_local(tmp_path)
    with pytest.raises(ValueError):
        inference.predict(np.full(44,np.nan),SCHEMA,tmp_path)
    with pytest.raises(ValueError):
        inference.predict(np.ones((1,44)),SCHEMA,tmp_path)
    (tmp_path/"forehand_classifier.joblib").write_bytes(b"untrusted")
    write(tmp_path/"model_metadata.json",dict(version="old"))
    with pytest.raises(ValueError):
        inference.load_local(tmp_path)


def test_dev_separation(monkeypatch,data):
    parts = []
    rows = [dict(expertise=["beginner","expert"][y],fps=20,invalid_fraction=.1,pose_coverage=.9) for y in data.y]
    monkeypatch.setattr(ds,"inventory",lambda:({"train":rows,"validation":rows},{"revision":"demo"},{}))
    monkeypatch.setattr(ds,"load_part",lambda p,r:parts.append(p) or data)
    ds.development()
    assert parts == ["train","validation"]


def test_final_guard(tmp_path,monkeypatch):
    import sys
    monkeypatch.setattr(sys,"argv",["train","evaluate"])
    with pytest.raises(SystemExit):
        cli.main()
    monkeypatch.setattr(cli,"RESULT",tmp_path/"saved.json")
    write(cli.RESULT,{"saved":True})
    monkeypatch.setattr(cli,"load_part",lambda *a:pytest.fail("test reloaded"))
    cli.final(None,None)


@pytest.mark.parametrize("family",GRIDS)
def test_fit(data,family):
    pytest.importorskip("sklearn")
    params = {k:v[0] for k,v in GRIDS[family].items()}
    if "n_estimators" in params:
        params["n_estimators"] = 5
    model = pipeline(family,"movement",params).fit(data.X[:30],data.y[:30])
    assert model["impute"].statistics_[0] == pytest.approx(np.median(data.X[1:30,2]))
    assert ("scale" in model.named_steps) == (family in ("logistic","svc"))
    if family=="dummy":
        assert not model.predict(data.X).any()
    other = pipeline(family,"movement",params).fit(data.X[:30],data.y[:30])
    np.testing.assert_array_equal(model.predict(data.X),other.predict(data.X))


def test_roundtrip(data,tmp_path):
    pytest.importorskip("sklearn")
    from courtlab_training.export import export
    from courtlab_training.evaluation import evaluate
    model = pipeline("svc","movement",dict(kernel="linear")).fit(data.X,data.y)
    result,_ = evaluate(model,data)
    selected = dict(family="svc",params=dict(kernel="linear"),validation=result,beats_dummy=True)
    audit = dict(fingerprint="synthetic",revision="1",split={"train":{"participants":[1,2]}})
    export(model,selected,audit,data,tmp_path)
    out = inference.predict(data.X[0],SCHEMA,tmp_path)
    assert out["predicted_class"] == model.predict(data.X[:1])[0]
    assert "expert_decision_score" in out
    with (tmp_path/"forehand_classifier.joblib").open("ab") as f:
        f.write(b"corrupt")
    with pytest.raises(ValueError,match="checksum"):
        inference.load_local(tmp_path)


def test_majority_reference(data):
    from courtlab_training.evaluation import majority_reference
    report = majority_reference(data,data,folds(data)[0])
    assert report["recording"]["confusion"] == [[20,0],[20,0]]
    assert report["participant"]["correct"] == 10
    assert report["mean"] == pytest.approx(1/3)
