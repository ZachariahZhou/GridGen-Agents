"""Persistent, validation-gated RSI over verified planning experience.

This controller changes advisory policies, never model weights, requirements or
engineering validators. One controller has one learning stream. Validation and
probe requests are reserved before learning and cannot be ingested.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
from pathlib import Path

from .artifacts import atomic_json, digest
from .planning_memory import PlanningMemory, compatibility_signature
from .planning_policy import (PlanningPolicy, OnlinePlanningPolicy, distill_policy,
                              verified_evidence, write_promotion_receipt)


class VerifiedExperienceContext(OnlinePlanningPolicy):
    """Updates only through controller.observe, never through a task's context."""
    mode = 'read_only'

    def __init__(self, policy, path):
        self.policy=policy
        self.policy_hash=policy.policy_hash if policy else None
        self.memory=PlanningMemory(path,mode='read_only')
        self.path=self.memory.path

    def initial_context(self,request):
        return self.policy.initial_context(request) if self.policy else dict(
            policy_hash=None, lessons=[], advisory_only=True)

    def retrieve(self,bundle,limit=4):
        # The supplied snapshot is cumulative. Use exactly the same retrieval
        # serialization for candidate, incumbent and serving contexts.
        return self.memory.retrieve(bundle,limit)


class RSIController:
    def __init__(self, root, *, protected_requests=None):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.state_path = self.root/'state.json'
        with self._lock():
            if not self.state_path.exists():
                self._write(dict(schema='verified_online_rsi_v1', compatibility=compatibility_signature(),
                    protected_hashes=sorted({digest(r) for r in protected_requests or []}),
                    active=None, generations={}, observations=[], events=[], last_evidence=None))
            state = self.state()
            if protected_requests is not None and sorted({digest(r) for r in protected_requests}) != state['protected_hashes']:
                raise ValueError('Reserved requests are immutable; create a new experiment')
        self.memory = PlanningMemory(self.root/'experience.sqlite')

    @contextmanager
    def _lock(self):
        with (self.root/'controller.lock').open('a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def _write(self, state):
        state = {k:v for k,v in state.items() if k != 'state_hash'}
        atomic_json(self.state_path, dict(state, state_hash=digest(state)))

    def state(self):
        state = json.loads(self.state_path.read_text())
        if state['state_hash'] != digest({k:v for k,v in state.items() if k != 'state_hash'}):
            raise ValueError('RSI state hash mismatch')
        if state['compatibility'] != compatibility_signature():
            raise ValueError('RSI source compatibility changed; replay evidence in a new controller')
        return state

    @staticmethod
    def _event(state, kind, **details):
        state['events'].append(dict(sequence=len(state['events'])+1, kind=kind,
            utc=datetime.now(timezone.utc).isoformat(), **details))

    def context(self):
        """The current strategy and earlier observations; ingestion is always explicit."""
        active = self.state()['active']
        policy=PlanningPolicy(self.root/active['path']) if active else None
        return VerifiedExperienceContext(policy,self.memory.path)

    def validation_context(self,generation,*,candidate):
        """Both arms read identical frozen evidence; only policy advice differs."""
        state=self.state();record=state['generations'][generation]
        if record['status']!='candidate' or record['parent']!=state['active']:
            raise ValueError('Candidate or incumbent no longer matches validation')
        proposed=PlanningPolicy(self.root/record['path'],allow_candidate=True)
        active=state['active']
        policy=proposed if candidate else PlanningPolicy(self.root/active['path']) if active else None
        return VerifiedExperienceContext(policy,proposed.path)

    def observe(self, planner_root, *, final_path=None, delivery=None):
        """Replay completed learning traces only; unchanged runs are not extra evidence."""
        planner_root = Path(planner_root).resolve()
        source = json.loads((planner_root/'source_contract.json').read_text())
        request_hash = digest(source['request'])
        if request_hash != source['request_hash']:
            raise ValueError('Observation source request hash mismatch')
        with self._lock():
            state = self.state()
            if request_hash in state['protected_hashes']:
                raise ValueError('Protected validation/probe request cannot enter RSI memory')
            result = self.memory.ingest_run(planner_root, final_path)
            if delivery is not None:
                result['delivery_promoted'] = self.memory.verify_delivery(
                    planner_root, delivery['brief'], delivery['output'], final_path)
            key = digest(dict(root=str(planner_root), request_hash=request_hash))
            if not any(r['id'] == key for r in state['observations']):
                state['observations'].append(dict(id=key, root=str(planner_root), request_hash=request_hash))
            self._event(state, 'observation', request_hash=request_hash, result=result)
            self._write(state)
        return result

    def propose(self, model, *, distiller=distill_policy):
        """Freeze cumulative evidence, then distill once; failures never replace incumbent."""
        with self._lock():
            state = self.state()
            if any(g['status'] in ('distilling','candidate') for g in state['generations'].values()):
                raise ValueError('An RSI candidate is still pending')
            generation = f'g{len(state["generations"]):04d}'
            folder = self.root/'generations'/generation
            folder.mkdir(parents=True, exist_ok=True)
            snapshot = folder/'evidence.sqlite'
            # An interrupted pre-registration snapshot is harmless and replaceable.
            if snapshot.exists():
                raise ValueError('Orphan snapshot; inspect before resuming proposal')
            self.memory.snapshot(snapshot)
            evidence = verified_evidence(snapshot)
            fingerprint = digest(evidence)
            if not evidence or fingerprint == state['last_evidence']:
                snapshot.unlink()
                snapshot.with_suffix('.provenance.json').unlink(missing_ok=True)
                folder.rmdir()
                self._event(state,'proposal_skipped',reason='no_new_verified_evidence')
                self._write(state)
                return dict(status='no_new_verified_evidence')
            parent = state['active']
            training = sorted({o['request_hash'] for o in state['observations']})
            if set(training) & set(state['protected_hashes']):
                raise ValueError('Protected request appeared in learning history')
            state['generations'][generation] = dict(status='distilling', parent=parent,
                evidence_hash=fingerprint, evidence_count=len(evidence),
                path=str((folder/'candidate.json').relative_to(self.root)))
            self._event(state,'distillation_started',generation=generation)
            self._write(state)
        try:
            document = distiller(snapshot,model,folder,training)
            verified = PlanningPolicy(folder/'candidate.json',allow_candidate=True)
            if document['policy_hash'] != verified.policy_hash:
                raise ValueError('Distiller returned another policy')
        except Exception as exc:
            with self._lock():
                state=self.state()
                state['generations'][generation].update(status='distillation_failed',error_type=type(exc).__name__)
                self._event(state,'distillation_failed',generation=generation,error_type=type(exc).__name__)
                self._write(state)
            raise
        with self._lock():
            state=self.state()
            state['generations'][generation].update(status='candidate',hash=document['policy_hash'])
            state['last_evidence']=fingerprint
            self._event(state,'candidate_ready',generation=generation,policy_hash=document['policy_hash'])
            self._write(state)
        return dict(status='candidate',generation=generation,policy_hash=document['policy_hash'],
                    path=str(folder/'candidate.json'),evidence_count=len(evidence))

    def decide(self, generation, baseline_paths, candidate_paths):
        """Compare with the actual incumbent; all paired requests must be reserved."""
        with self._lock():
            state=self.state(); record=state['generations'][generation]
            if record['status'] != 'candidate':
                raise ValueError('Generation is not a pending candidate')
            if record['parent'] != state['active']:
                raise ValueError('Candidate incumbent changed; fresh paired validation required')
            path=self.root/record['path']
            policy=PlanningPolicy(path,allow_candidate=True)
            if policy.policy_hash != record['hash']:
                raise ValueError('Candidate policy hash changed')
            baseline_paths=list(map(Path,baseline_paths));candidate_paths=list(map(Path,candidate_paths))
            incumbent_hash=state['active']['hash'] if state['active'] else None
            for p in baseline_paths:
                if json.loads(p.read_text()).get('policy_hash') != incumbent_hash:
                    raise ValueError('Validation used another incumbent policy')
            for p in baseline_paths+candidate_paths:
                row=json.loads(p.read_text())
                if row['request_hash'] not in state['protected_hashes']:
                    raise ValueError('Validation request was not reserved')
                if not row.get('protocol_hash'):
                    raise ValueError('Validation needs a frozen protocol hash')
            receipt=write_promotion_receipt(path,baseline_paths,candidate_paths,baseline_arm='memory')
            decision=receipt['decision']
            record.update(status='promoted' if decision['promoted'] else 'rejected',decision=decision)
            if decision['promoted']:
                PlanningPolicy(path)  # Re-read the persisted independent evidence before activation.
                state['active']=dict(generation=generation,path=record['path'],hash=record['hash'])
            self._event(state,'promotion' if decision['promoted'] else 'rejection',generation=generation,decision=decision)
            self._write(state)
            return decision

    def abandon(self, generation, reason):
        """Recover a pending/crashed update without changing the serving policy."""
        if not reason.strip():
            raise ValueError('Abandonment requires a reason')
        with self._lock():
            state=self.state();record=state['generations'][generation]
            if record['status'] not in ('distilling','candidate'):
                raise ValueError('Only pending updates can be abandoned')
            record.update(status='abandoned',reason=reason)
            state['last_evidence']=None  # Permit an explicit retry; prior files remain immutable.
            self._event(state,'abandonment',generation=generation,reason=reason)
            self._write(state)

    def rollback(self, generation, reason):
        if not reason.strip():
            raise ValueError('Rollback requires a reason')
        with self._lock():
            state=self.state();record=state['generations'][generation]
            if record['status'] != 'promoted':
                raise ValueError('Rollback target was not promoted')
            policy=PlanningPolicy(self.root/record['path'])
            previous=state['active']
            state['active']=dict(generation=generation,path=record['path'],hash=policy.policy_hash)
            self._event(state,'rollback',previous=previous,target=generation,reason=reason)
            self._write(state)
