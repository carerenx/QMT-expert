"""Scale a known A144-v17 ETF result to 2500 without changing the strategy.

python -m Stragety.RedisQMT.CrossAssetRotation.research.small_capital_reference
Positive control / feasibility study, NOT independent strategy discovery.
"""
import ast
import argparse
import inspect
import json

from Stragety.RedisQMT.A144.research import replay_frozen_window as frozen

OUT=frozen.ROOT/'output/analysis/etf_small_capital_reference_20261117'


def capitalized_replay():
    tree=ast.parse(inspect.getsource(frozen.replay))
    function=tree.body[0]
    function.args.kwonlyargs.append(ast.arg(arg='capital'))
    function.args.kw_defaults.append(ast.Constant(value=2500.))
    class Capital(ast.NodeTransformer):
        def visit_Constant(self,node):
            if isinstance(node.value,(int,float)) and node.value==90000:
                return ast.copy_location(ast.Name(id='capital',ctx=ast.Load()),node)
            return node
    tree=ast.fix_missing_locations(Capital().visit(tree))
    namespace=dict(vars(frozen))
    exec(compile(tree,'<capital-only-frozen-replay>','exec'),namespace)
    return namespace['replay']


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full-market',action='store_true')
    parser.add_argument('--stage',choices=('all','continuous'),default='all')
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    declaration=dict(capital=2500,known_prior='A144 v17 ETF window previously returned 23.63% with 90000; known result, no claim of discovery',
        changes='capital only; no tuning',fees='original per-order minimum 5',
        data='frozen 420 ETF code-days with hashes; no network',
        scope='fixed known window and routing only; requires independent future validation')
    (OUT/'declaration.json').write_text(json.dumps(declaration,indent=2),encoding='utf-8')
    policy=frozen.load_policy(frozen.ROOT/'Stragety/RedisQMT/A144/A144_v17_MonthMomentumTrendContinuation.py','small_capital_reference_policy')
    provider=frozen.FullArchivedData(policy) if args.full_market else frozen.ArchivedData(policy)
    days=provider.sessions
    benchmark=frozen.pd.read_pickle(frozen.CACHE/'daily/000905.SH_none.pkl').set_index('stime')
    warm=benchmark.loc[benchmark.index<days[0]].tail(60)
    needed=benchmark.loc[warm.index[0]:days[-1]]
    if len(warm)!=60 or not needed.volume.gt(0).all():
        raise ValueError('Legacy benchmark contains zero-volume placeholders; old 20.456% result is invalidated. Use verified year data.')
    run=capitalized_replay()
    results={}
    for stage,sessions in (('train',days[:40]),('validation',days[40:]),('continuous',days)):
        if args.stage=='continuous' and stage!='continuous':
            continue
        provider.sessions=sessions
        destination=OUT/(stage+'_full' if args.full_market else stage)
        summary,curve,fills=run(policy,provider,.001,destination,args.full_market,capital=2500.)
        if args.full_market:
            frozen.pd.testing.assert_frame_equal(curve,frozen.pd.read_csv(OUT/stage/'equity.csv',dtype={'date':str}),check_exact=False,atol=1e-7,rtol=0)
            frozen.pd.testing.assert_frame_equal(fills,frozen.pd.read_csv(OUT/stage/'fills.csv',dtype={'date':str,'signal':str,'execution_stamp':str}),check_exact=False,atol=1e-7,rtol=0)
            summary['full_market_and_frozen_routing_equal']=True
        summary['annualized_pct']=((summary['final_equity']/2500)**(244/len(sessions))-1)*100
        results[stage]=summary
        print(stage,json.dumps(summary),flush=True)
    (OUT/('results_full.json' if args.full_market else 'results.json')).write_text(json.dumps(results,indent=2),encoding='utf-8')


if __name__=='__main__':
    main()
