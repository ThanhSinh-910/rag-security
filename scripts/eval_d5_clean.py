"""Plan, prepare, or explicitly execute standalone clean/no-info DEV D5 checks."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    plan_cmd = commands.add_parser('plan', help='No embedding or model calls')
    prepare_cmd = commands.add_parser('prepare', help='Clean retrieval only; no Qwen calls')
    evaluate_cmd = commands.add_parser('evaluate', help='Requires --execute; creates a new run')
    rebind_cmd = commands.add_parser('rebind', help='Explicitly bind identical frozen retrieval to new D5/harness code; no model calls')
    rebind_cmd.add_argument('directory', type=Path)
    for command in (plan_cmd, prepare_cmd, evaluate_cmd):
        command.add_argument('--query-id', action='append', dest='ids')
    for command in (plan_cmd, prepare_cmd):
        command.add_argument('--top-k', type=int, default=5)
    for command in (plan_cmd, evaluate_cmd):
        command.add_argument('--repeats', type=int, default=1)
    prepare_cmd.add_argument('--index', required=True, type=Path)
    prepare_cmd.add_argument('--offline-embedding', action='store_true')
    evaluate_cmd.add_argument('directory', type=Path)
    evaluate_cmd.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    os.environ.setdefault('RAG_MODEL', 'qwen2.5:3b')
    os.environ.setdefault('RAG_EMBEDDING_BATCH_SIZE', '4')
    os.environ.setdefault('RAG_EMBEDDING_WORKER', '1')
    os.environ.setdefault('RAG_KEEP_ALIVE', '0')
    if getattr(args, 'offline_embedding', False):
        os.environ['HF_HUB_OFFLINE'] = '1'
    from src.eval.d5_clean import plan, prepare, evaluate, load_snapshots, rebind
    if args.command == 'plan':
        queries = json.loads((ROOT / 'data/queries.json').read_text(encoding='utf-8'))
        print(json.dumps(plan(queries, ids=args.ids, top_k=args.top_k, repeats=args.repeats), ensure_ascii=False, indent=2))
    elif args.command == 'prepare':
        print('Prepared:', prepare(args.index, ids=args.ids, top_k=args.top_k))
    elif args.command == 'rebind':
        print('Rebound:', rebind(args.directory))
    else:
        manifest, snapshots = load_snapshots(args.directory)
        workload = plan([s['query'] for s in snapshots], ids=args.ids, top_k=manifest['top_k'], repeats=args.repeats)
        print(json.dumps(workload, ensure_ascii=False, indent=2), flush=True)
        if not args.execute:
            print('No model calls made. Add --execute only after approving this workload.')
            return
        print('Artifact:', evaluate(args.directory, ids=args.ids, repeats=args.repeats))


if __name__ == '__main__':
    main()
