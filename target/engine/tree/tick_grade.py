from search import D, WIDTH, Evaluator, sha256, struct, subprocess


class TickEvaluator(Evaluator):
    def __init__(self, paper, control, engine='grade.cjs'):
        self.control=control
        self.groups=paper['primary_size']//256
        words=paper['w']
        assert self.groups*256==paper['primary_size']<=len(words)
        lengths=[len(words[i*256]) for i in range(self.groups)]
        view_ticks=paper.get('view_ticks',[[0,t] for t in lengths])
        assert lengths==[t for c,t in view_ticks]
        assert view_ticks==sorted(view_ticks,key=lambda pair:(pair[0],-pair[1]))
        assert len({tuple(pair) for pair in view_ticks})==self.groups
        assert all(len(words[i])==lengths[i//256] for i in range(paper['primary_size']))
        self.encode=struct.Struct(f'<{self.groups}H')
        self.votes=self.inverted=self.ties=0
        self.trace=sha256()
        self.p=subprocess.Popen(['node',str(D/engine)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        assert super().call(['init',paper['m'],words,paper['y'],WIDTH,paper['primary_size']])

    def call(self,msg):
        assert msg[0] in ('scan','batch')
        results=[]
        for fixed_hits,counts in super().call(msg):
            assert len(counts)==self.groups
            score=fixed_hits
            record=[]
            for hits in counts:
                flip=self.control.higher(256-hits,hits)
                score+=256-hits if flip else hits
                record.append(hits+512*flip)
                self.inverted+=flip
                self.ties+=int(hits==128)
            self.votes+=len(record)
            self.trace.update(self.encode.pack(*record))
            results.append((score,score))
        return results

    def receipt(self):
        return dict(votes=self.votes,inverted=self.inverted,ties=self.ties,sha256=self.trace.hexdigest())
