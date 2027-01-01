"""Run from ml. Training never asks the loader for test data."""
import argparse
import json

from courtlab_data.dataset import write
from courtlab_data.forehand import read
from . import SEED, REPORT, MODELS, ART
from .dataset import development, inventory, load_part
from .folds import folds
from .evaluation import evaluate, majority_reference
from .export import export, verify
from .selection import compare

LOCK = REPORT/"test_started.json"
RESULT = REPORT/"test_result.json"


def final(valid,audit):
    if RESULT.exists():
        print(json.dumps(read(RESULT),indent=2))
        return
    model = verify(valid,audit)
    meta = read(MODELS/"model_metadata.json")
    manifest,_,_ = inventory()
    with LOCK.open("x") as f:
        json.dump({"checksum":meta["checksum"],"fingerprint":audit["fingerprint"]},f)
    test = load_part("test",manifest["test"])
    result,scores = evaluate(model,test,bootstrap=True)
    write(RESULT,dict(checksum=meta["checksum"],fingerprint=audit["fingerprint"],test=result))
    meta["test"] = result
    write(MODELS/"model_metadata.json",meta)
    write(MODELS/"evaluation_metrics.json",dict(validation=meta["validation"],test=result))
    print(json.dumps(result,indent=2))
    from .plots import performance
    performance("test",result,test.y,scores)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action",choices=("inspect","train","verify","evaluate"))
    parser.add_argument("--seed",type=int,choices=[SEED],default=SEED)
    parser.add_argument("--quick",action="store_true")
    parser.add_argument("--confirm-final",action="store_true")
    args = parser.parse_args()
    if args.quick and args.action != "train":
        parser.error("--quick requires train")
    if args.action=="evaluate" and not args.confirm_final:
        parser.error("Review validation first. One-time evaluation requires --confirm-final")
    train,valid,audit = development()
    if args.action=="verify":
        verify(valid,audit)
        print("Local checksum, schema, dataset and validation predictions verified")
        return
    if args.action=="evaluate":
        return final(valid,audit)
    splits, details = folds(train)
    report = ART/"smoke" if args.quick else REPORT
    write(report/"dataset.json",audit)
    write(report/"folds.json",details)
    write(report/"majority_reference.json", majority_reference(train,valid,splits))
    print(json.dumps(dict(missing=audit["missing"],folds=details),indent=2))
    from . import plots
    plots.dataset(audit["split"])
    if args.action=="inspect":
        print("Development arrays verified. Test checks limited to metadata and headers.")
        return
    if LOCK.exists() or RESULT.exists():
        raise ValueError("Test evaluation started. Training closed.")
    from .inference import versions
    print(versions())
    model,selected,results,ranked,scores = compare(train,valid,splits,report,args.quick)
    if args.quick:
        print("Smoke only. No full experiment, export or test evaluation.")
        return
    export(model,selected,audit,valid)
    plots.comparison(results,ranked)
    plots.performance("validation",selected["validation"],valid.y,scores)
    print("Development model saved:",selected["family"],"Test remains reserved.")


if __name__ == "__main__":
    try:
        main()
    except (OSError,ValueError,ImportError,KeyError) as error:
        raise SystemExit(str(error)) from error
