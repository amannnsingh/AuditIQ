"""Validate shipped project JSON against the published Microsoft schema contracts."""
import argparse
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from jsonschema import validators
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT7

from build_model import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=ROOT/"report")
    parser.add_argument("--output", type=Path, default=ROOT/"verification/pbir_validation.json")
    args = parser.parse_args()
    cache={}
    base="https://developer.microsoft.com/json-schemas/"
    mirror="https://raw.githubusercontent.com/microsoft/json-schemas/main/"

    def retrieve(uri):
        if not uri.startswith(base):
            raise ValueError(f"Unexpected schema reference: {uri}")
        if uri not in cache:
            try:
                with urlopen(uri,timeout=20) as response:
                    content=json.load(response)
            except HTTPError:
                try:
                    with urlopen(mirror+uri.removeprefix(base),timeout=20) as response:
                        content=json.load(response)
                except HTTPError as exc:
                    raise ValueError(f"Missing published schema reference: {uri}") from exc
            cache[uri]=Resource.from_contents(content,default_specification=DRAFT7)
        return cache[uri]

    registry=Registry(retrieve=retrieve)
    report=args.project
    files=sorted([*report.rglob("*.json"),*report.rglob("*.pbip"),*report.rglob("*.pbir"),*report.rglob("*.pbism")])
    failures={}
    count=0
    for file in files:
        obj=json.loads(file.read_text(encoding="utf-8-sig"))
        uri=obj.get("$schema")
        if not uri:
            continue
        try:
            spec=retrieve(uri).contents
            validator=validators.validator_for(spec)(spec,registry=registry)
            for error in validator.iter_errors(obj):
                key=f"{file.name}: {list(error.path)} {error.message[:240]}"
                failures[key]=failures.get(key,0)+1
            count+=1
        except Exception as exc:
            error=exc
            while error.__cause__ is not None:
                error=error.__cause__
            failures[f"{file.name}: {error}"]=1
    result={"validated_files":count,"retrieved_schemas":len(cache),"errors":failures}
    args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,indent=2))
    return int(bool(failures))


if __name__=="__main__":
    raise SystemExit(main())
