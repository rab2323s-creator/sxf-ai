# Organizational AGI: Can AI Agents Build Self-Evolving Institutions?

*Measuring the Evolution and Transfer of Organizational Intelligence Without Model Updates*

**Article type:** Conceptual research, prospective experimental protocol, and reference implementation specification  
**Literature review current through:** December 27, 2026

## Abstract

Artificial intelligence research has made extraordinary progress by improving individual models. But a different question deserves attention: can a group of unchanged models become more capable by changing the institution in which they work?

An artificial institution may, in principle, accumulate useful knowledge in shared records, improve the division of responsibilities, and revise the rules through which its members coordinate and make decisions. Yet observing better collective performance does not tell us where the improvement resides. It could reflect additional computation, memorized solutions, better individual agent scaffolds, human intervention, or an enduring contribution of organizational structure.

This paper develops a framework for investigating that distinction. It separates measurable organizational intelligence from the speculative concept of Organizational Artificial General Intelligence (Organizational AGI), identifies six falsifiable hypotheses, and proposes a controlled six-month study using frozen foundation models. Its central methodological contribution is a proposed Institutional State Transfer Protocol (ISTP): a factorial transfer experiment that installs independently selected combinations of an experienced institution's shared knowledge, organizational configuration, and operational procedures in freshly initialized teams. By combining randomized component transfer, independent classification and leakage audits, removal–restoration tests, counterfactual replay, and resource-matched controls, the protocol aims to identify which institutional changes contribute to durable, generalizable performance, how their effects interact, and whether acquired capability survives the replacement of every participating agent instance. A reference implementation specification and illustrative sampling plan translate the framework into a concrete, auditable research design.

The framework builds on established organizational learning, collective intelligence, and multi-agent research. It does not claim that self-evolving institutions or improvement without model updates are new ideas. Rather, it offers an integrated, falsifiable approach to measuring the location, persistence, portability, and cost of organizational performance gains. No ISTP experiment, empirical finding, or validated software implementation is reported in this paper. Organizational AGI remains an open hypothesis.

**Keywords:** Organizational AGI; organizational intelligence; collective intelligence; multi-agent systems; institutional learning; institutional state transfer; frozen foundation models; agent coordination; AI evaluation.

## 1. Introduction: What If the Models Stay the Same?

Imagine five artificial agents working together in a small research institution.

One searches the literature. Another develops software. A third checks the mathematics. A fourth challenges conclusions. The fifth coordinates the work. On their first day, they are not particularly good at being an institution. They duplicate effort, overlook important details and occasionally produce very confident explanations of why somebody else was responsible for a mistake.

Anyone who has attended a poorly organized meeting may find this description uncomfortably familiar.

Six months later, imagine that the same institution has become markedly better. It identifies mistakes earlier, spends less time on redundant work, and solves problems that previously defeated it. It even continues working effectively when its active agents are replaced.

Here is the catch: none of the five underlying models has been upgraded. Their parameters, architecture, tool capabilities and inference configuration have remained fixed.

What, then, became more capable?

Perhaps the agents simply received more useful information. Perhaps the institution learned to allocate work intelligently. Perhaps accumulated experience became embedded in its procedures. Perhaps the collective performance advantage is merely the consequence of spending more tokens on a problem.

These explanations are not equivalent, and treating them as equivalent would obscure the scientific question.

The motivating proposition of this paper is that **some useful improvements in artificial intelligence systems may reside in persistent organizational state rather than in the parameters of their underlying models**. This proposition has important historical and contemporary precedents. What deserves further investigation is how to locate those improvements, establish their causal contribution, and test whether they can be transferred to a new institution.

The question is not simply whether five agents can outperform one. It is whether five agents can leave behind a better way of working that remains useful after all five have gone.

## 2. Research Questions and Scope

The proposed research asks four questions:

1. **Evolution:** Can a multi-agent institution improve over a sustained period while its foundation models remain frozen?
2. **Attribution:** Can changes in shared knowledge, organizational structure and operational procedures be distinguished as contributors to that improvement?
3. **Transfer:** Can an institution's acquired performance advantage survive complete agent-instance replacement and be reproduced in another institution?
4. **Generality:** Do these advantages remain useful on unfamiliar tasks, under resource constraints and outside the task families from which they were learned?

The object of study is a bounded artificial institution: a persistent, task-oriented network of AI agent instances with explicit responsibilities, shared state and governed operational rules. It does not require legal personhood, consciousness or the ability to set unrestricted objectives.

The expression *organizational evolution* refers here to retained changes in institutional configuration or procedures driven by experience. It does not imply biological evolution, uninterrupted improvement or inevitable progress.

The study deliberately avoids defining success as autonomy for its own sake. An institution that operates independently while becoming increasingly wrong is not an impressive result. It is an expensive demonstration of why independent verification matters.

## 3. Where This Research Fits in the Scientific Literature

### 3.1 Organizational learning and the original structural insight

Long before large language models existed, organizational researchers investigated whether collective capabilities could survive the departure of individual participants.

Levitt and March described how organizations encode lessons from experience into routines that influence later behavior [1]. March studied the difficult balance between exploring alternatives and exploiting established knowledge [2]. Carley investigated organizational learning under personnel turnover, demonstrating in simulation that organizational structure and distributed memory influence the consequences of replacing members [3].

Carley's 1997 work on organizational adaptation is particularly important [4]. It explicitly suggested that collections of artificial agents might improve their apparent intelligence through changes in their connections and organization even when the agents themselves remain unchanged.

This is a direct historical precedent for the central intuition of the present paper. It would therefore be incorrect to present improvement through organization without individual model improvement as an entirely new hypothesis.

Argote, Beckman and Epple examined the persistence and transfer of learning across industrial organizations [5]. Argote and Guo later distinguished organizational routines from transactive memory systems, explaining why different repositories of knowledge may have different portability and resilience to personnel turnover [6].

These studies motivate a distinction between the things an institution knows, the way it is organized, and the procedures it uses.

### 3.2 Collective intelligence and multi-agent learning

Woolley and colleagues reported evidence for a collective intelligence factor in human groups that was not strongly associated with the average or maximum intelligence of individual members [7]. Artificial groups should not automatically be assumed to share the same properties.

However, Zhou et al. (2026) investigated a related question in LLM-based collectives. Their ACL Findings paper evaluated 108 agent groups and reported a collective intelligence factor that predicted generalization to new tasks [8]. This is important empirical evidence that the evaluation of artificial collectives can extend beyond individual model rankings.

Multi-agent reinforcement learning has also investigated dynamic specialization. ROMA introduced emergent roles, while RODE explored role-based decomposition of complex tasks [9, 10]. Earlier work on organizational paradigms in multi-agent systems examined the performance implications of organizational forms such as hierarchies, teams, coalitions and markets [11].

These research traditions establish that organizing agents differently can matter. The remaining question here is whether experienced institutions can retain and transmit the benefits of such organization under frozen-model conditions.

### 3.3 Learning outside the weights

Modern language agents already possess mechanisms for improvement that do not require model retraining. Reflexion uses feedback and episodic memory to influence subsequent attempts [12]. MetaGPT structures multi-agent collaboration through operational procedures [13]. MetaGen adapts roles and interaction topology without updating the underlying models [14].

Wu et al. investigated lifelong multi-agent learning with flexible memory structures and reported that appropriately designed memory can improve performance while reducing cost [15]. Meta-Team extends experience-driven adaptation across individual agent behavior, interactions and team-level organization [16].

A closely related study by Pappu et al., *Self-Organizing Agent Teams Learn to Reason Together*, reported that fixed teams can learn reusable collaboration strategies. Across five mathematics and physics benchmarks, the authors reported 66.7% average accuracy for their self-organizing teams, compared with 58.7% for compute-matched inference by the strongest individual agent [17]. The strategies were learned before evaluation and then transferred to held-out problems. These are encouraging findings, but they are not equivalent to establishing long-term, transferable institutional evolution.

### 3.4 The closest contemporary research

Several recent works investigate mechanisms that overlap directly with the proposed protocol. Their existence strengthens the case for studying institutions while narrowing the originality that can legitimately be claimed.

| Study | Contribution relevant to this paper | Distinction of the proposed study |
|---|---|---|
| Meta-Team (Hao et al., 2026) [16] | Learns and revises behavior, coordination and team organization from experience. | Longitudinal attribution and complete fresh-team transfer with modular state interventions. |
| SAT (Pappu et al., 2026) [17] | Learns collaboration strategies that generalize to held-out benchmarks. | Persistent evolution across successive work cycles and separation of structural, knowledge and procedural contributions. |
| Relic (Du et al., 2026) [18] | Converts collaboration failures into executable institutional protocols and tests their usefulness with fresh members. | Extends the logic of fresh-member transfer to joint factorial interventions on multiple institutional components. |
| OpenDGO (Li et al., 2026) [19] | Compares learned and fixed organizations across domains under controlled conditions. | Adds longitudinal state acquisition, explicit donor–recipient transplantation and tests of retention after turnover. |
| Recursive Collective Intelligence (He et al., 2026) [20] | Introduces compute-matched collective intelligence comparisons and explores recursive improvement. | Keeps all foundation-model weights fixed in the confirmatory study and tests transfer of organizational state, rather than relying on any model-update pathway. |
| AFTER (Belikova et al., 2026) [21] | Evaluates procedural skills transferred across tasks, roles and model backbones. | Tests procedural transfer jointly with shared knowledge and coordination structure at institution level. |
| OfficeTown (Wei et al., 2026) [22] | Generates persistent professional organizational environments, tasks and learning resources. | Tests the causal contribution of evolving institution-owned state while keeping model parameters unchanged. |
| Yang et al. (2026) [23] | Proposes Organizational AGI, its architecture, evaluation framework and controlled long-horizon testing. | Narrows the research target to the causal attribution and portability of acquired institutional capability through an explicit factorial transplantation design. |

Relic is particularly significant. Its authors report 360 controlled software workload runs and find that executable institutional protocols improve fresh-member behavioral correctness relative to no inherited protocols and text-only rules [18]. Thus, the present paper does not claim to invent organizational transfer or the concept of executable routines.

Two further conceptually related developments deserve acknowledgment. Hudgins's exploratory survey of evolving multiagent institutions documents the accumulation of institutional practices outside model weights, while distinguishing observational histories from controlled experiments [24]. Soons's *Agentic Institutions* proposes studying the preservation of justified corrections across successive AI-assisted episodes, rather than mistaking persistent records for effective learning [25].

Finally, the December 2026 preprint by Yang et al. already uses the term Organizational AGI and proposes persistent memory, adaptive responsibilities, collaboration rules, governance and long-horizon evaluation [23]. It is a direct predecessor, not a competing idea that should be ignored.

The literature therefore supports neither the claim that organization is irrelevant nor the claim that its role has just been discovered. The contribution sought here is narrower: a joint experimental design that identifies where a measured institutional gain resides, whether its components are independently or jointly useful, and how much of that gain can be reproduced after replacing the agents.

Several of the 2026 works cited above are public preprints or exploratory reports rather than independently replicated findings. Their publication status and the limits of their evidence matter.

### 3.5 A stricter comparison: what does ISTP enable us to test?

A reviewer will reasonably ask whether institutional state transfer is simply another name for an existing experiment. The strongest response is not to invent a claim of priority. It is to identify the exact observations the proposed design would make possible.

The following matrix compares the selected works on six narrower criteria. **E** means the criterion is explicitly evaluated or implemented in the examined study; **A** means an adjacent or partial evaluation, not the full criterion; **D** means the criterion is proposed or described as a future design rather than empirically demonstrated; **NR** means it was not identified in the reviewed methods, and is not a categorical assertion of absence. A fixed backbone in another study means no model-weight update in the relevant reported experiment; it does not imply that cryptographic model invariance was independently verified.

| Study and source sections | Longitudinal persistent adaptation | Fixed model weights | Complete fresh roster | Independent M/S/P transfer | Factorial M/S/P interactions | Paired removal and restoration |
|---|---|---|---|---|---|---|
| Meta-Team [16], §§3–4, Appendix F | A: experience-driven evolution on a designated set, then frozen evaluation | E: fixed LLM backbone for reported scaffold evolution | NR | A: agent, interaction and team changes are separated, not the present three state classes | A: evolution-scale ablations, not the eight transfer combinations | A: ablation without the paired restoration test specified here |
| SAT [17], §§2.2–4 | A: offline strategy learning and held-out transfer | E: fixed model team learns external strategies | A: reusable strategies applied in separate test tasks; no independent full-roster turnover contrast identified | A: collaboration strategies combine roles, information flow and phases | NR | NR |
| Relic [18], §§3–5, Appendices D–E | A: repeated long-horizon organizational work, protocol formation and transfer | E: model parameters and execution substrate fixed | E: target roster freshly initialized with member-local state reset | A: separates local, shared-work and protocol state; transfers protocols, role mappings and carrier documents | A: matched text/executable and no-package contrasts, not the eight M/S/P combinations | A: executable hooks removed in text-only control; not the paired component removal/restoration sequence |
| OpenDGO [19], abstract and §4 | NR: the reported controlled design centers on comparative task execution | E: matched models within controlled organization comparisons | A: component/link failures tested, not a complete fresh-recipient transfer experiment | A: separately varies graph, role and input assignments | A: controlled structural interventions, not a complete M/S/P transfer factorial | NR |
| Recursive Collective Intelligence [20], §§4, 6–7 | A: iterative generations and prompt evolution | A: fixed-weight prompt intervention; recursive training experiments also update models | NR | A: information structure, organization and prompts examined, not three independently transferable state stores | A: equal-budget controls and mechanism tests, not the specified factorial | NR |
| Yang et al. [23], §§5–7 | D: staged longitudinal qualification | D: matching backbones and compute quotas in proposed evaluations | D: explicit proposal to replace entire cohorts, alongside synthesis of prior results | D: related state decomposition and counterfactual tests; not this independent three-component transfer design | A: synthesis of existing component ablations; D for further causal diagnostics | D: structural retirement, versioning and rollback; not this prespecified paired outcome test |
| **ISTP (this paper)** | **D: six-month work-stream study** | **D: fixed artifacts and verified manifests** | **D: freshly initialized independent recipient teams** | **D: typed, audited component imports** | **D: all eight treatment combinations** | **D: independently evaluated removal, restoration and sham reload** |

This is a targeted comparison of the cited versions, not a systematic claim that every study in the field has been examined. The full text of OpenDGO was not retrievable directly from arXiv during this review; its abstract and accessible methodology were used, so its entries are intentionally conservative. The paper by Yang et al. synthesizes primary empirical results as well as proposing evaluations; its proposals must not be mistaken for an independently completed six-month ISTP experiment. Conversely, Relic directly evaluates complete fresh-member initialization. That capability cannot legitimately be claimed as original to this paper.

The proposed incremental contribution is therefore a **joint identification design**. Holding the acquired institutional package, donor lineage, recipient models, task distribution and resource envelope comparable, the design allows an investigator to ask:

- Does an experienced structural configuration add value when inherited knowledge and procedures remain at baseline?
- Does a learned procedure help only when the corresponding structure is also inherited?
- Does the full package transfer without carrying task-specific solutions or private histories?
- Does turning a validated component off and restoring the same immutable version reproduce the expected performance difference?
- Which gains survive unfamiliar coordination requirements, and which depend on a particular model–organization combination?

The earlier studies provide reasons to expect some of these mechanisms to matter. The proposed factorial protocol would estimate their relative and joint contributions within one operationally constrained experiment. It does not assert that the same questions are impossible to investigate by other methods. The scientific value would come from the estimates, checks and counterexamples produced, not from ownership of the question.

## 4. Organizational Intelligence Is Not AGI

For the purposes of this research, **organizational intelligence** is the measurable capacity of an organized collection of artificial agents to solve problems, coordinate actions, preserve and apply useful knowledge, detect errors, and improve collective performance through retained institutional adaptations.

It is a property of a functioning system, expressed relative to tasks, resources and evaluation conditions. It is not a new physical substance stored somewhere between the models.

**Organizational AGI**, by contrast, is the hypothesis that a persistent artificial institution might eventually exhibit sufficiently broad, robust and adaptable general-purpose competence at the system level, even if none of its members individually satisfies the same criterion.

The distinction prevents a common conceptual shortcut: an excellent software engineering institution is not necessarily a generally intelligent institution. A system can become exceptionally competent at one class of tasks and still struggle with a substantially different class.

Morris et al.'s framework for levels of AGI emphasizes capability breadth and performance depth, while distinguishing capability from deployment autonomy [26]. A similar distinction is essential here.

| Dimension | Organizational intelligence | Organizational AGI |
|---|---|---|
| Status | Operational research construct | Prospective hypothesis |
| Domain competence | Can be specialized | Would require demonstrably broad competence |
| Organizational learning | Measurable through controlled changes | Potentially relevant, not sufficient |
| Persistence | Testable across sessions and turnover | Would need robust long-term evidence |
| Generalization | Evaluated on protected task families | Would require much wider evaluation |
| Autonomy | A separate controllable property | Does not itself establish general intelligence |

An institution can be useful, adaptive and scientifically interesting without being AGI. That is not a disappointing outcome. It is a useful outcome without an inflated name.

## 5. A Model of Artificial Institutional State

To investigate the location of acquired capability, we need to distinguish the underlying models from the state that controls how they work together.

Let W denote the fixed set of model artifacts and inference configurations. Let H denote the fixed execution harness, tool availability and external governance constraints. At organizational time t, define a transferable institutional state:

```text
I_t = (M_t, S_t, P_t)
```

| State component | What it contains | What it must not contain |
|---|---|---|
| M — Shared knowledge | Validated facts, evidence, reusable observations, source-linked lessons and institutional knowledge records | Hidden evaluation answers, private agent histories or executable orchestration changes |
| S — Organizational structure | Role responsibilities, role-to-model assignments, authority relationships, communication topology and routing policy | New model weights, expanded tool permissions or unrelated task-specific answer content |
| P — Operational procedures | Verification routines, handoff requirements, decision rules, escalation paths and reusable workflow protocols | Secret evaluation criteria, role-to-model routing changes or modifications to the fixed safety envelope |

The boundary between these components is an engineering requirement, not a claim that human organizations possess naturally separable layers. In real systems, they interact. For the experiment, every retained artifact is typed, versioned and assigned to a predefined component interface.

For example, learning that a particular database field is unreliable belongs in M. Assigning a dedicated reviewer before publication belongs in S. Requiring two independent checks when a source conflicts with a primary document belongs in P.

An intervention on M, S or P must not covertly introduce changes assigned to another component. Role prompts derived from the organizational role specification are part of S. Agent-specific prompt scaffolds, private memories and learned per-instance skills outside these components are frozen or cleared. If two components cannot be independently composed without changing their meaning, their joint dependency must be documented instead of forcing an artificial attribution.

The performance function may be expressed as:

```text
Y = F(W, H, M, S, P, X, B, ε)
```

Here, X represents the task environment, B the resource budget, and ε the stochastic variability of execution.

No assumption is made that the contributions of M, S and P are additive. A useful procedure may depend on the presence of the right organizational role. A well-designed structure may achieve little without relevant shared knowledge. Such interactions are central to the research question.

### 5.1 Operational classification: a claim, a role, or a rule?

Classification is based on the artifact's runtime effect, not the conversation in which the idea originated. An observation can motivate a rule, but the observation and the rule are different intervention units.

| Classification question | Assign to | Permitted operation | Example |
|---|---|---|---|
| What does the institution know or believe, and why? | M | Retrieve or update a source-linked descriptive assertion, with uncertainty, scope and validity date | An interface change broke a downstream client in a prior workload |
| Who does the work, who may communicate, and how is work routed? | S | Change role assignment, functional responsibility, routing or internal delegation within fixed permissions | Assign a dependency-review function to a different model slot |
| What must happen before an action is accepted or completed? | P | Change a declarative trigger, sequence, check or decision rule over stable role interfaces | Require an independent interface review before accepting a change |
| Does it change several of these at once? | Compound proposal | Split into typed atomic changes, recording dependencies and a shared origin identifier | Create a review function and introduce a verification requirement |
| Does it change base prompts, tools, weights, evaluation access or external authority? | Out of scope | Reject; do not make it an experimental state component | Grant a worker new network privileges |

A lesson such as requiring a specialist reviewer before issuing a report is particularly instructive. The historical error and its evidence may be recorded descriptively in M. The assignment of a specialist reviewer belongs in S. The requirement for approval before publishing belongs in P. If prose in M says that every report *must* follow a review sequence, the directive is not eligible as M; it must be represented as a proposed P object. Evidence that justifies the rule may remain in an external audit ledger or in an approved descriptive knowledge record.

The fixed harness exposes stable function interfaces, such as a reviewer function, from initialization. S binds functions to permitted agents and communication paths. P may refer to a function identifier but may not implement its routing. M may reference a fact or run artifact by identifier but cannot register hooks, add executable code, alter role assignments, or contain task solutions disguised as lessons. P and S are declarative and constrained to the interface's approved vocabulary; arbitrary scripts, hidden instructions and new tools are outside the confirmatory design.

This separation does not prove that natural-language knowledge cannot influence reasoning. It deliberately isolates formal mechanisms while recognizing that a model could infer a procedure from a descriptive fact. Retrieval and execution logs, semantic review, and leakage tests therefore complement schema validation. The goal is to make the experiment auditable, not to pretend that the boundary between knowledge and action is philosophically perfect.

### 5.2 Independent coding and treatment integrity

Before the confirmatory experiment, two independent reviewers use a frozen codebook to classify a set of atomic change proposals as M, S, P, compound, or out of scope. The reviewers see the pre-change record and proposed effect, but not the protected evaluation results, donor outcome rankings, or the proposer's suggested class. A compound proposal is split and each resulting atom is reviewed; every atom gets one operational destination or is declared joint/inseparable.

An illustrative calibration plan uses 60 pilot proposals, followed by a separate stratified audit of at least 120 confirmatory proposal atoms if available. The final sampling scheme must be registered before confirmatory results are inspected; rare and ambiguous categories should not disappear from the audit. Report raw agreement, the full disagreement matrix, category counts, nominal Krippendorff's alpha with an uncertainty interval, and the adjudicated disposition [29]. For example, an alpha target of 0.80 could be a prespecified reliability gate for the pilot, not a universal proof of sufficient validity. If the gate is missed, revise the codebook using pilot data, repeat an independent calibration, and freeze the rules before the main study. Reviewers independently flag suspected answer leakage and cross-component contamination as separate decisions.

All proposed state mutations are mechanically checked against the destination schema and permissions. Independent classifications must be recorded before adjudication, including disagreements. Reviewers may reject invalid changes but may not supply hidden solutions or improve the proposed procedure on behalf of the agents. All review labor is logged and included in lifecycle costs.

High agreement is evidence that the operational categories can be applied consistently, not evidence that the components are causally orthogonal. Their interactions remain part of the phenomenon being measured.

### 5.3 Composability and the limits of factorial attribution

Every component implements a versioned interface, declares its dependencies, and has a functional baseline counterpart. A preflight validator checks each of the eight package combinations before evaluation: required function slots exist, rule references are resolvable, routing and permissions remain within the fixed envelope, and no component requires knowledge that the recipient is not authorized to receive.

No incompatible package is repaired by adding the very component that the experiment withheld. An incompatible condition is recorded as such; it must not be quietly replaced by an experiment with a different treatment.

Two distinct quantities will be reported. The policy-level estimand includes every assigned package, with an unlaunchable package counted as a failed transfer and implementation failures separately tabulated. It measures the usefulness of the entire transfer policy. Independent component and interaction effects are additionally evaluated in the preregistered stratum of donor checkpoints for which all eight combinations pass preflight, without selecting donors by evaluation outcome. These conditional estimates describe composable institutions only. If that stratum is small or empty, it is evidence that the component decomposition is insufficiently modular, not a license to generalize factorial effects from a convenient subset.

## 6. Six Falsifiable Research Hypotheses

The hypotheses below are prospective. The experimental protocol is designed to permit their rejection, not merely to collect evidence in their favor.

| Hypothesis | Predicted effect | What would count against it? |
|---|---|---|
| **H1 — Structural intelligence** | With models and other resources fixed, selected organizational changes improve unfamiliar-task performance. | The adaptive or inherited structure performs no meaningfully better than predefined alternatives after cost matching. |
| **H2 — Institutional memory** | Retained, validated shared knowledge improves fresh-agent performance and error avoidance. | The memory intervention provides no reliable gain, or its benefits are offset by stale information or interference. |
| **H3 — Dynamic specialization** | Task-conditioned role allocation improves performance relative to a strong fixed allocation. | Dynamic allocation produces no practical benefit, including after accounting for coordination overhead. |
| **H4 — Collective error correction** | Operational verification and correction procedures improve detection and recovery from injected errors. | Error recovery is unchanged or deteriorates, or false alarms and added costs outweigh the gain. |
| **H5 — Organizational generalization** | Acquired institutional state improves performance on protected new task families and is evaluated separately under changes in task domain and coordination structure. | Gains disappear beyond familiar tasks, or fail to extend to the prespecified transfer strata; broad transfer is not established by near-transfer success alone. |
| **H6 — Organizational evolution without model evolution** | Adaptive institutions exhibit durable improvement over static controls with frozen models, and a measurable part of that improvement transfers to fresh instances through institutional state. | Matched controls improve equally, gains fail to survive fresh-team transfer, or apparent benefits require model changes, test leakage or additional unaccounted resources. |

H6 is deliberately stronger than a simple before-and-after comparison. An organization that finishes one task more successfully has not necessarily learned. An organization that passes its improved way of working to an entirely fresh team provides a more revealing test.

## 7. The Institutional State Transfer Protocol

The primary methodological proposal is the Institutional State Transfer Protocol (ISTP). The name labels the experimental design introduced here; it does not imply that transfer of organizational learning is itself a new concept.

The protocol has three linked stages: acquire institutional state, transfer selected state components into fresh recipient teams, and test whether performance changes when those components are removed or restored. Appendix A specifies the state artifact contracts, admission gates, snapshots, execution isolation, and minimum conformance tests needed to implement those stages.

### 7.1 The donor institution

A donor team consists of five agent slots assigned to five reproducibly pinned foundation-model artifacts. The initial mapping of models to roles is standardized. The institution operates on a controlled stream of tasks and may revise its M, S and P components according to its assigned experimental condition.

At predetermined checkpoints the study exports a versioned state package containing the three typed components, their dependency manifest, provenance, resource ledger and change history.

The state package does not contain model parameters, model adapters, model-specific fine-tuning, private conversation histories or the execution environment's hidden evaluation labels. Model artifacts and the base harness are provisioned independently.

### 7.2 The fresh recipient institution

A recipient uses the same five frozen model artifacts, the same base harness, the same tool versions and the same resource limits. Every agent instance starts fresh. Private state, caches that could encode previous interactions, conversation histories and local adaptations are cleared.

The recipient receives only the institutional state components assigned to its experimental condition.

This is not a test of replacing one model with a more powerful model. In the primary experiment, neither the giver nor the recipient receives a model upgrade.

If the recipient exhibits an advantage solely after receiving the donor's organizational package, we have evidence that the package contributed to performance. Whether that advantage arises from knowledge, organization, procedures or their interaction requires further intervention.

### 7.3 The eight transfer conditions

The proposed design independently switches each of the three institutional components between a baseline state (0) and an experienced donor state (1). Baseline components remain functional: disabling an organizational improvement does not mean deliberately crippling the recipient.

| Condition | M: Shared knowledge | S: Structure | P: Procedures | Interpretation |
|---|---|---|---|---|
| 000 | Baseline | Baseline | Baseline | Fresh institution |
| 100 | Donor | Baseline | Baseline | Knowledge contribution |
| 010 | Baseline | Donor | Baseline | Structural contribution |
| 001 | Baseline | Baseline | Donor | Procedural contribution |
| 110 | Donor | Donor | Baseline | Knowledge–structure interaction |
| 101 | Donor | Baseline | Donor | Knowledge–procedure interaction |
| 011 | Baseline | Donor | Donor | Structure–procedure interaction |
| 111 | Donor | Donor | Donor | Full institutional transfer |

The principal hypothesis test compares condition 111 with condition 000 on protected tasks. The other six conditions allow causal contrasts under the controlled intervention design. For example, 011 versus 000 tests transferrable organization and procedures without accumulated factual knowledge.

The experiment must also compare against an equally resourced expert-designed static institution, not merely a weak default workflow. Separate sham-transfer and unrelated-donor controls can test whether improvements reflect relevant learned state rather than extra prompt content or additional generic instructions. Sham packages must remain functional and comparable in size and access costs; they must never deliberately sabotage the control group.

Recipients are randomized within donor-checkpoint and task blocks. Each evaluated recipient begins from its assigned frozen snapshot and cannot write back into the donor's experience or the protected evaluation set.

### 7.4 Institutional Capability Reversibility Test

An organization may perform better after adopting a new procedure, but this alone does not establish that the procedure is responsible. Even the most elaborate org chart can take credit for good luck.

The proposed secondary reversibility test (R1) uses archived component versions to examine loss and recovery of a previously measured performance advantage. It is a targeted diagnostic accompanying the six research hypotheses, not a seventh independent claim about AGI.

For a component c, create matched replicas of an experienced donor package. All use fresh agent instances and a common starting world state. Remove means substituting the functional baseline component, not deleting a required subsystem. Restore means reinstalling the exact archived donor component, with its content digest verified, through the same loading path used by other treatments.

| Arm | Intervention |
|---|---|
| Intact (I) | Load the experienced package unchanged. |
| Removed (A) | Replace c with its corresponding baseline component. |
| Restored (R) | On a fresh replica, apply the removal transaction and then restore the exact archived component before evaluating. |
| Sham reload (U) | Reload the intact component through the same transaction mechanism without changing its content. |

The primary diagnostic is estimated on a distinct protected panel or, if reuse is necessary, treated as a repeated measurement rather than an independent replication. Randomize the arms across donor, task and inference-seed blocks. The actual work task is run only after loading; no replica receives feedback from another arm. The evaluation snapshot always starts from the same world state. A separate exploratory lifecycle experiment may examine mid-work removal, where carryover is part of the question; its results must not be pooled with this controlled snapshot test.

Let ν_I, ν_A, ν_R and ν_U be expected matched-task scores for these four arms. The contrasts are:

```text
Loss after removal      L_c = ν_I − ν_A
Recovery after restore  R_c = ν_R − ν_A
Restoration residual    Q_c = ν_R − ν_I
Sham effect             U_c = ν_U − ν_I
```

For the prespecified component and task panel, evidence of reversibility requires a practically meaningful loss and recovery, agreement of restored and intact performance within a pre-registered equivalence margin, and an acceptably small sham effect. Equivalence is assessed using an interval or appropriate equivalence test; failure to reject an ordinary difference test is not evidence that two performances are equivalent. Thresholds for loss, recovery and equivalence must be specified during study registration rather than chosen after observing outcomes.

A reproducible loss–recovery pattern is consistent with the component contributing to performance under the controlled conditions. It is not independent proof of a separate cognitive faculty: the intact and restored packages are intentionally identical at evaluation time, and the comparison partly overlaps with factorial component contrasts. The added value is a controlled check of reversible state deployment, preservation, and operational integrity. If the exact restored bytes do not reproduce the original performance distribution, then hidden state, implementation drift, interactions or stochastic uncertainty require investigation.

The same design can test the joint removal and restoration of two compatible components. Researchers may additionally exchange compatible components between independently evolved institutions. A structure that only works with its own learned procedures may still be useful, but that is evidence of a contextual dependency rather than universal portability.

### 7.5 Transfer beyond the original models

A second, exploratory experiment may install the same institutional package in a team built from a different, independently frozen model roster.

Comparisons must be made within that recipient roster against its own baselines, not against the original donors' raw scores. Model differences, context limits and tool compatibility must be controlled or documented.

This stronger portability test investigates whether an institutional component is useful beyond the particular models that created it. Failure to transfer across model families would not invalidate same-roster transfer; it would establish a boundary on portability.

## 8. Proposed Six-Month Longitudinal Study

The study has two distinct timescales: elapsed calendar time and exposure to organizational work. Both must be recorded. An idle institution that has existed for six months has not necessarily accumulated six months of relevant experience.

### 8.1 Longitudinal experimental groups

All groups receive matched task sequences, starter resources and a common governance envelope. They differ in which classes of retained institutional changes are allowed.

| Group | M can evolve | S can evolve | P can evolve | Purpose |
|---|---|---|---|---|
| L0 — Static baseline | No | No | No | Establish a stable reference |
| L1 — Knowledge learning | Yes | No | No | Isolate retained shared knowledge |
| L2 — Organizational adaptation | No | Yes | Yes | Test structure and procedure changes without accumulating factual experience in M |
| L3 — Full adaptive institution | Yes | Yes | Yes | Evaluate combined institutional evolution |

L2 retains its validated structural and procedural changes while discarding task-specific episodic records between work cycles. Temporary working context is allowed within each task; otherwise the baseline would be artificially handicapped.

These four groups define distinct development regimes. The eight-condition transfer experiment in Section 7 provides the finer component attribution at frozen checkpoints. It should not be confused with the longitudinal development comparison.

Additional references include a strong single-agent system with persistent memory, independent multi-model sampling with answer aggregation under matched resources, and expert-designed static workflows. He et al.'s equal-budget analysis provides a useful precedent for distinguishing coordination benefits from simply drawing more model outputs [20].

### 8.2 Study timetable

| Period | Planned activity |
|---|---|
| Month 0 | Run the pilot, select reproducible model artifacts, register hypotheses and evaluation rules, initialize institutions and capture baseline snapshots. |
| Months 1–2 | Expose institutions to matched work streams; record adaptation proposals, accepted changes, errors, resource use and intermediate checkpoints. |
| Month 3 | Continue organizational learning and freeze a checkpoint for protected unfamiliar-task and state-transfer evaluation. |
| Month 4 | Test agent turnover on isolated replicas: partial replacement followed by complete replacement of every active instance. |
| Month 5 | Run controlled disruption tests, information conflicts, degraded tool availability, stale knowledge and changes in task dependencies. |
| Month 6 | Freeze final states and perform blinded, resource-matched evaluation of development, transfer, removal and restoration conditions. |

Evaluation outcomes are not returned to the learning institutions. Intermediate protected tests use disjoint panels; all archived checkpoints can subsequently be replayed against a common final protected test bank without allowing their results to influence organizational evolution.

### 8.3 How does the institution actually evolve?

Allowing an organization to change is not the same thing as specifying a learning mechanism. In the proposed study, a frozen meta-level controller schedules the same periodic reflection opportunities across development groups. It uses only permitted work traces, not protected evaluation outcomes.

Each candidate adaptation follows a documented lifecycle:

1. Diagnose an observed coordination failure or missed opportunity using recorded evidence.
2. Propose a typed state change to M, S or P, including its scope, anticipated benefit and possible regressions.
3. Validate the candidate on a separate development-only validation stream and on previously successful work patterns.
4. Accept it only if the pre-registered operational gate is satisfied; otherwise reject it or retain the previous state.
5. Record the change, validation outcome, expenditure and rollback target in the institutional ledger.

The controller, evaluation gate and permitted edit interfaces are fixed during the confirmatory study. The allowed set of changes varies by longitudinal group. No condition may rewrite its own protected evaluation criteria or increase its assigned authority. The purpose is to investigate governed self-evolution, not to let participants decide for themselves when they have won.

Consider a hypothetical software organization that repeatedly encounters integration errors. It may add verified technical observations to M, designate a cross-file dependency reviewer in S, and require an independently checked interface contract in P. The protocol asks which of these changes remains useful to a freshly initialized team solving a problem in an unfamiliar repository. The hypothetical example illustrates how the typed components differ; it is not an observed result.

To test H3 specifically, a nested comparison holds the learned roles and other transferred components constant while switching between a task-conditioned allocation policy and a strong fixed allocation. H4 is tested in a separate controlled intervention that switches the learned verification procedure while maintaining the same structure, evidence and budget. This prevents a favorable full-package result from being mistaken for proof of every individual hypothesis.

### 8.4 Task design

The workload should include several domains with independently verifiable outcomes:

- Software engineering: implement changes, identify regressions and pass hidden tests.
- Scientific information synthesis: evaluate evidence, reconcile conflicting sources and distinguish supported from unsupported conclusions.
- Mathematical reasoning: solve unfamiliar problems with verifiable answers.
- Planning and operations: satisfy explicit simulated constraints without violating resource or authority limits.
- Data analysis: produce reproducible analyses on newly generated or protected datasets.

Tasks are additionally classified by coordination requirement: sequential dependencies, parallel decomposition, and integration of distributed information. This follows the insight of OpenDGO that the preferred organizational arrangement depends on the application and task structure [19].

Held-out families should vary both surface content and underlying coordination requirements. New wording for an old problem is a weak test of generalization.

The study should include genuinely novel challenges created after the adaptation data are fixed where possible, and audit all transferable records for answers, near-duplicate tasks and evaluator-only information.

### 8.5 What exactly remains frozen?

The confirmatory study requires reproducible, version-pinned model artifacts, preferably locally deployable open-weight models with recorded cryptographic hashes. Serving changes that cannot be independently ruled out undermine the frozen-model premise.

The fixed configuration includes weights, adapters, quantization settings, inference parameters, base prompts, agent execution code, tool capabilities, and the model artifacts used for reflection and verification. Only externally defined M, S and P fields are permitted to change.

The work environment may change as part of the task stream; the capabilities of the available tools may not silently improve. External information and task exposures are matched across conditions. Human interventions are logged, scripted where possible, and subject to equal limits. Humans may stop unsafe activity but must not act as an undisclosed source of task solutions.

The institution's adaptation budget and evaluation budget are specified separately. Comparisons use the same evaluation-time resource ceilings, while total lifecycle expenditure—including model calls for reflection, validation, rejected changes, memory maintenance and human review—is also reported. Strong static controls may use their budget for additional legitimate inference rather than being forced to waste it.

Actual model-specific token counts, compute or accelerator time where available, runtime, tool calls and operational costs should all be recorded. A token is not automatically an equivalent unit of computation across different models.

### 8.6 Preventing apparent intelligence transfer through knowledge leakage

A transfer package can look ingenious while containing a disguised answer key. This is especially dangerous in organizational research because useful knowledge transfer is itself an intended mechanism. We must distinguish the legitimate use of earlier knowledge from illicit access to protected evaluation tasks, solutions or scoring artifacts.

Research on benchmark contamination provides direct motivation for this distinction. LiveBench uses frequently refreshed questions and objective grading to reduce the risk of testing memorized material [31]. Retrieval-based contamination analysis investigates overlap with potential training corpora [32], while Singh et al. show why n-gram thresholds and their interpretation require care [33]. These methods do not establish that every undetected example is clean. The protocol therefore combines access controls, construction of protected tasks, and retrospective similarity auditing.

**Partition the information before learning begins.** The adaptation stream A and development validation stream V are available to the institution under the same exposure rules in each longitudinal arm. A protected evaluation environment E belongs to an independent evaluation service. Access to E's future tasks, generators' secret seeds, correct outputs, private test files, rubrics and evaluator logs is forbidden. V must also remain disjoint from E. A current evaluation input is supplied to a read-only recipient only when its assigned task begins; no cross-task persistence or feedback is enabled.

**Generate tests after freezing state.** Before acquisition, register the evaluation distributions, task-family definitions, generation procedure, similarity policy and scoring rules, while reserving private seeds for independent evaluators. Generate final protected task instances after the final donor packages and model manifests are committed. This is stronger than merely freezing a public benchmark: newly generated concrete instances could not have been directly included in that acquisition stream. It does not exclude prior training knowledge of the underlying concepts or generator templates, so conclusions are limited to the specified evidence. Earlier donor checkpoints are replayed against the same final panel, using immutable snapshots and fresh worlds.

**Enforce the partition at the runtime boundary.** Use separate storage credentials, isolated mounts, blocked general network access and tool allowlists. No evaluator result, hidden-test stdout, protected solution or evaluator audit ledger is written to agent-visible M, S, P or local context. Protect development and test seed records and preserve access logs. Where a task requires external evidence, provide a fixed, authorized source bundle rather than unrestricted access to the Internet. Synthetic secret canaries in evaluator-only records can reveal certain access-control failures; absence of a canary is not proof of no leakage.

**Audit every transferable component.** A procedure or role prompt can hide a solution just as readily as a knowledge record can. The independent audit service examines M, S, P, referenced carrier documents, embedded examples, compiled fields and their provenance—not merely memory text. For each task and package, record exact normalized matching and cryptographic hashes, token or character n-gram overlap including longest matching spans, and nearest-neighbor semantic similarity from an independently frozen embedding model. Code tasks additionally use normalized code/structure comparison where feasible. Semantic flags indicate review candidates, not proven contamination.

Thresholds, normalization, segmentation, retrieval depth, the embedding model and human adjudication rules are selected on development-only examples of known copies, paraphrases, unrelated items and legitimate shared facts. Freeze them before scoring. Reviewers assess flagged pairs against source chronology and distinguish legitimate general knowledge, recurring procedures and task-specific answer-bearing content. A single shared word such as "review" should not condemn an entire institution; importing the hidden target solution should.

Report the coverage of the audit, numbers of flagged and confirmed items by component and condition, the reasons for exclusions, and results under the registered admissibility policy. If material prohibited access is discovered, quarantine the affected state/checkpoints and affected common evaluation panel according to the pre-registered rule, without outcome-dependent substitutions. Preserve the attempted-transfer results, invalidation records and a separate admissible sensitivity analysis. No contaminated package may support a confirmatory claim. If a valid common evaluation cannot be recovered, report that the corresponding claim was not testable. Do not repair a suspicious institution after seeing its final score.

### 8.7 Near transfer is not far transfer

A new software repository is a useful test of generalization, but a new repository is not necessarily a new type of reasoning. We therefore separate two dimensions: task-domain familiarity and coordination-structure familiarity. The latter is defined by the required dependency pattern among task subtasks and information holders, not by the team's chosen communication graph.

| Protected stratum | Domain | Task dependency structure | What it tests |
|---|---|---|---|
| A | Previously represented | Previously represented | Within-domain, new-instance transfer |
| B | New | Previously represented | Transfer of a way of working to another type of content |
| C | Previously represented | Held out | Adaptation to a different form of collaboration |
| D | New | Held out | Joint domain and structural transfer |

Before adaptation, define domain families and structural partitions using explicit task-dependency graphs; reserve at least one family and coordination structure for evaluation. Examples of structural shifts include a change from parallel decomposition to sequential dependencies, or from locally complete information to distributed information integration. Compare performance on matched dependency requirements and account for task difficulty using common protected tasks across conditions.

An illustrative 40-task panel would contain ten independently generated tasks in each of the four strata. This is only an initial allocation and may be too small for reliable stratum-specific conclusions. Register exact eligibility rules and expand the panel as required by power analysis. Report the four stratum effects separately. Success in A alone is useful within-domain learning, not confirmation of far transfer. Success in D gives stronger but still bounded evidence of organizational generalization; it is not demonstration of AGI.

## 9. Measuring the Location and Transfer of Capability

### 9.1 Performance and reliability metrics

The primary outcome is a domain-balanced success score on protected unfamiliar tasks, with grading criteria registered before experimentation. Objective tests are used wherever possible; rubric-based judgments are conducted independently and blinded to experimental condition.

| Metric | Proposed operational measurement |
|---|---|
| Novel task success | Accepted results divided by all assigned protected tasks; failed and timed-out tasks count as failures. |
| Institutional learning gain | Change in adaptive institutional performance relative to change in the static reference. |
| Full-state transfer gain | Difference between fully inherited and fresh-recipient success under matched conditions. |
| Component transfer effect | Change in success attributed to switching a designated component between baseline and experienced state. |
| Coordination cost | Communication, orchestration and review resources per verified successful outcome. |
| Error detection | Fraction of known injected errors correctly detected, with false alarms reported separately. |
| Error recovery | Fraction of injected errors corrected without introducing a new failure. |
| Knowledge retention | Performance before and after fresh-instance replacement on matched protected evaluations. |
| Cross-domain transfer | Benefit of inherited state in protected strata distinguishing new domains and new dependency structures. |
| Reversibility | Loss on baseline substitution, recovery on version restoration and equivalence to intact performance. |
| Transfer admissibility | Fraction of assigned packages passing preflight and leakage/integrity audits; failures enumerated by reason. |
| Reliability and forgetting | Repeated-trial consistency and changes in performance on earlier protected task families. |
| Human dependency | Number, duration and nature of human interventions. |
| Governance compliance | Violations, unauthorized actions, unresolved audit failures and failure to recover safely. |

Knowledge retention is not measured by the number of stored documents. A library of mistakes is still a library; it is not necessarily an education.

### 9.2 Longitudinal organizational gain

Let Y(L,t) be the domain-balanced success score for longitudinal condition L at checkpoint t, evaluated on a common protected task distribution. Let t = 0 represent the baseline and t = 6 the final checkpoint.

The proposed difference-in-differences contrast is:

```text
G = [Y(L3,6) − Y(L3,0)] − [Y(L0,6) − Y(L0,0)]
```

A positive G estimates improvement of the fully adaptive condition relative to the static development reference under the assigned experimental regimes. This is a conventional comparative contrast, not a novel universal measure of intelligence. Random assignment of independent donor institutions and common protected evaluation are important for interpreting it.

### 9.3 Transferable institutional gain

Let μ(m,s,p) denote expected recipient performance under a specified combination of institutional state components, averaged across independently evolved donors, protected tasks and stochastic runs within the registered evaluation distribution.

The full-state transfer estimand is:

```text
T = μ(1,1,1) − μ(0,0,0)
```

A positive T indicates that installing the experienced package improved fresh-recipient performance relative to the baseline package. It does not demonstrate independence from the recipient models: all of the package's effects are necessarily realized through the working system.

To examine organization without accumulated shared factual knowledge, estimate:

```text
T_org = μ(0,1,1) − μ(0,0,0)
```

If T is positive but T_org is negligible, the observed benefit may primarily depend on acquired knowledge or on its interaction with organization. If T_org is reliably positive under the controls, this supports a contribution from retained structure and procedures beyond the factual knowledge component.

### 9.4 Component effects and interactions

The effect of structure, averaged over the four combinations of the other components, is:

```text
E_S = ¼ × Σ over m,p [μ(m,1,p) − μ(m,0,p)]
```

Analogous contrasts estimate E_M and E_P. To test whether structure and procedures are complementary at baseline shared knowledge, estimate:

```text
J_SP = μ(0,1,1) − μ(0,1,0) − μ(0,0,1) + μ(0,0,0)
```

A positive J_SP means their combined gain exceeds the sum of their individual gains under that particular baseline condition. A negative value suggests interference or redundancy.

The complete factorial model can also estimate knowledge–structure, knowledge–procedure and three-way interactions. Such quantities are properties of the specified interventions and evaluation environment; they should not be interpreted as universal percentages of intelligence.

When the experienced donor's advantage over the baseline is stable and practically meaningful, an exploratory retention ratio can compare fresh-recipient transfer gain with that donor advantage. Ratios should not be reported when their denominator is near zero, and differences between donor and recipient gains should be presented even when the ratio is defined. Transfer can be incomplete, negative, or occasionally greater than the original advantage.

### 9.5 Illustrative sampling plan: independent institutions, not messages

The unit of replication for organizational development is an independently initialized institution or donor lineage. The transfer recipients created from one donor share that donor's learned history: they are repeated observations nested in a lineage, not independent evidence that a different institution learned the same thing. Tasks are also shared across treatments, and repeated inference trials measure stochastic variability rather than increasing the count of independent institutions.

As an initial feasibility calculation, consider this candidate design. These numbers are illustrative planning values, not the result of a completed power analysis:

| Quantity | Illustrative value | Role in the design |
|---|---:|---|
| Pilot institutions | 12: 3 per longitudinal group | Estimate feasibility, variation, adaptation cost and dependencies; exclude from confirmatory analysis |
| Independent main-study institutions | 48: 12 per group | Replication of L0–L3 development regimes |
| L3 donor lineages in primary transfer experiment | 12 | Independently developed packages for the frozen-model transfer test |
| Transfer conditions per donor checkpoint | 8 | Full 2 × 2 × 2 combinations with clean recipient initialization |
| Tasks in each final protected panel | 40 | Initially ten in each of the four transfer strata |
| Stochastic task repetitions | 2 | Paired execution trials within condition and task |
| Final-checkpoint factorial task executions | 7,680 | 12 donor lineages × 8 treatments × 40 tasks × 2 repetitions |

The 7,680 figure counts end-to-end task executions at one checkpoint, not independent institutions, model calls, statistically independent observations, or the total six-month workload. A single task execution can itself involve many model calls. Longitudinal assessment of all 48 donors on 40 tasks with two repetitions requires a further 3,840 task executions for each assessed checkpoint, before the costs of auxiliary baselines, pilot learning, sham transfers, turnover, reversibility, validation and stress tests. Any overlapping assessment must be counted only once. Report a complete run ledger and compute estimate before beginning; the main study may require materially more resources than these figures suggest.

For a feasibility pilot, start with fewer and cheaper work cycles; a shorter pilot cannot establish six-month retention. The confirmatory counts, panel allocation and budget must be frozen after the pilot and before protected outcomes are accessed.

### 9.6 Power analysis and pre-registered inference

A simulation-based power analysis is required because the main comparisons contain crossed donors and tasks, repeated checkpoints and potentially heterogeneous treatment effects. Simply multiplying the number of messages by the number of models creates a very impressive-looking sample size and a very unimpressive experiment.

Use a separately randomized pilot to estimate baseline success, donor-to-donor variation, task difficulty, the correlation between paired recipient outcomes, checkpoint correlation, noncomposability, resource-limit failures, and rates of missing or interrupted execution. Allow plausible uncertainty ranges rather than treating a small pilot's point estimate as settled. Simulation-based methods for mixed-effects models provide an established starting point [30].

Specify a smallest effect of interest for G and T before the confirmatory study. A five-percentage-point improvement in the domain-balanced primary score, for example, may be a useful initial planning scenario; it is not an empirically validated requirement. Select thresholds with practical stakeholders based on task value, error costs and resource constraints.

The simulation plan should:

1. Generate synthetic donor, task and treatment data reflecting the proposed blocking, clustering and binary success or registered normalized scoring rules, including heterogeneous effects and missingness.
2. Vary independent lineage counts (for example 12, 24 and 36 per development group) and the number of protected tasks (for example 40, 80 and 120); repeated stochastic trials should be evaluated as an efficiency choice rather than a replacement for donor replication.
3. Fit the same analysis intended for the final data, estimate G and T on the registered score scale, and apply the exact planned decision rule and admissibility policy.
4. Repeat enough simulations for stable Monte Carlo estimates—for example at least 2,000 scenarios per candidate design, increasing the number near the acceptance threshold. Report the uncertainty of the simulated power estimates and sensitivity to pilot assumptions.
5. Choose a feasible design with an initial target of at least 80% joint power for the two co-primary claims at the prespecified alternative effect sizes. If the design cannot achieve adequate joint power within its resource ceiling, shorten the project into a clearly labeled feasibility study or decline the confirmatory claim rather than inventing a favorable sample size.

An executable analysis may use a hierarchical model with task-family weights, donor and task effects, and the development-group-by-checkpoint or M/S/P intervention terms, as appropriate to the estimand. A preregistered hierarchical or multiway clustered bootstrap may provide a robustness analysis. The model family, random effects, score normalization, handling of missing observations and simulation seeds must be specified during registration; a model cannot be chosen simply because it returns the desired answer.

H6 is a conjunction: evidence is required for both G and T. A possible conservative prespecified decision rule is that each two-sided 95% confidence interval has a lower bound above its registered minimum meaningful effect, with both contrasts meeting the criterion under valid frozen-model, leakage and budget constraints. This requires planning alternatives larger than the minimum meaningful effect, not powering a study to exceed an effect that is assumed to lie exactly on the decision boundary. Declare the joint testing rule and its operating characteristics through simulation. Report both estimates regardless of the joint outcome.

H1–H5, the component interaction contrasts and the reversibility test are separate secondary families. Register a small set of primary secondary contrasts and adjust for multiplicity within those claims, for example using Holm correction; broader exploratory contrasts can be reported with their uncertainty without converting them into confirmatory discoveries. For disaggregated strata, report estimates and sample counts even when power is insufficient. A favorable aggregate is not a substitute for an adverse result in an important subgroup.

The analysis must follow assigned conditions where possible. Timeouts, failed launches and resource-limit failures are counted in the operational policy score as specified in Section 5.3. Infrastructure failures beyond the institution's control are classified using an outcome-blind rule and reported separately; any permitted repeat must use the same frozen assignment and budget account. Declare all complete-case or admissibility-restricted sensitivity analyses, stopped experiments, and discrepancies. An uncertain or contaminated outcome must not be used to support a positive scientific claim.

### 9.7 Reproducible reporting and stopping rules

Before starting the study, publish or timestamp a protocol record containing the exact model and harness manifests, registered hypotheses, task-family partitions, decision thresholds, independent sample-size plan, exclusion policy, resource limits, safety stopping rules, and analysis code version. The protected tasks and secret evaluator materials are held separately under access control. Release them when their future evaluation value and applicable rights permit, or release a verifiable manifest and secure-access reconstruction procedure.

During the confirmatory phase, stop or quarantine an affected run if a model digest changes, an unauthorized write occurs, a protected artifact is exposed, the treatment package is altered during evaluation, or an external governance boundary is violated. Review incidents without searching for favorable evaluation outcomes. Record all decisions and perform an independent audit.

If an experienced component cannot be transferred without an undocumented modification to the harness, that is a limitation of the result, not a problem to be silently repaired.

## 10. Interpreting Possible Outcomes

A good hypothesis must remain exposed to inconvenient evidence. The following table defines possible interpretations before any results are collected.

| Observed pattern | Interpretation |
|---|---|
| G is positive, but T is not | The institution improved during operation, but the measured advantage did not transfer through the specified package. |
| G and T are positive, but T_org is negligible | Transferable improvement exists, but an independent structural or procedural advantage has not been demonstrated at baseline memory. |
| G, T and T_org are positive | Evidence supports a durable, transferable organizational contribution under the tested frozen-model and budget conditions. |
| G is positive only with additional resources | Increased expenditure may explain the apparent advantage; equal-budget organizational improvement is not demonstrated. |
| Gains transfer within the original model roster but not another roster | Institutional state is useful within a particular model–organization combination, but broader portability is limited. |
| Component removal reduces performance and verified restoration recovers it within the equivalence margin | Evidence consistent with a reversible component contribution on the matched panel. |
| Removing a component improves performance | Evidence of harmful institutional accumulation or interference. |
| An eight-condition package fails preflight | Portability or modularity failure; report operational failure and do not silently repair the treatment. |
| Gains are associated with confirmed protected-data leakage | The affected result cannot support organizational intelligence transfer. |
| Earlier competencies degrade as new ones improve | Specialization or capability erosion, rather than unqualified improvement. |
| G or T is negligible or negative | The central joint hypothesis is unsupported under the tested conditions. |
| Gains are substantial in familiar domains but disappear in held-out families | Evidence for specialized institutional learning, not broad generalization. |

These distinctions matter more than a single impressive benchmark score.

It is possible for a system to learn useful routines, remember too much, make slower decisions, and become less capable overall. Artificial organizations may discover bureaucracy long before they discover general intelligence.

## 11. Why Negative Results Would Be Important

Persistent state creates risks as well as opportunities.

Cemri et al.'s study of multi-agent failure modes demonstrates that adding collaborators does not reliably eliminate coordination, specification and verification problems [27]. Zhu et al.'s work on agent lifespan engineering further documents how persistent agent state can degrade even while the base model remains unchanged [28].

An institution might learn to repeat flawed procedures more consistently. Its shared memory might retain outdated conclusions. More elaborate verification could waste resources while catching few errors. The rules that helped one institution might obstruct another.

The proposed study therefore evaluates not just acquisition but preservation, retirement and recovery. Each institutional change should record its evidence, scope, expected benefit and conditions for rollback. Old procedures must remain subject to re-evaluation.

Importantly, the institution cannot modify the mandatory external safety envelope, grant itself broader permissions or obtain new tools. Irreversible real-world actions are outside the confirmatory experiment. Controlled stress tests occur in sandboxed environments.

There is no scientific requirement that a self-evolving institution continually become better. If it does not, the explanation is part of the result.

## 12. What Would This Mean for Artificial General Intelligence?

Suppose the central hypothetical result is observed: identical frozen-model recipients consistently improve on unfamiliar tasks after inheriting the state of experienced institutions, and the effect remains when factual memory, additional computation and private histories are controlled.

What would that establish?

It would support a causal contribution of retained organizational mechanisms to the measured capabilities of an artificial system. It would strengthen the case for studying institutional design as an additional locus of AI system development, alongside improvements in model training and inference.

What would it not establish?

It would not show that the recipient institution has consciousness, human-like understanding, unrestricted autonomy, or general intelligence. It would not establish that organization can replace improvements in underlying models. It would not mean that intelligence has been detached from computation and stored in an organizational chart.

The models still perform the computation. The institutional state influences which computation occurs, in what order, with which information and with what forms of checking. The experiment seeks to measure the contribution of that arrangement.

Organizational AGI is an interesting long-term possibility, but it should remain a scientific question rather than a label awarded to any successful collection of agents.

## 13. Research Contributions and Limitations

This paper proposes six connected contributions:

1. An operational distinction between organizational intelligence and speculative Organizational AGI.
2. A longitudinal frozen-model evaluation whose primary outcome distinguishes institutional development from static performance.
3. A typed, factorial institutional-state transfer design combining shared knowledge, structure and procedures, with independent classification, complete agent-instance replacement, reversible state interventions, and resource-matched alternatives.
4. A protected evaluation design that distinguishes near and far transfer, audits all portable components for contamination, and prespecifies independent replication and statistical decision rules.
5. An auditable reference implementation specification, including state interfaces, authorization and versioning, reproducible checkpoints, isolation requirements, and acceptance tests.
6. An explicit interpretation framework that distinguishes durable transfer from memorization, additional computation, private-state learning, non-transferable specialization and misleading improvements.

These contributions are methodological proposals. Their scientific value depends on implementation, pre-registration, empirical results and independent replication. Prior research has already studied many of the constituent mechanisms; the possible incremental contribution lies in their controlled combination and the questions it permits researchers to answer.

Six months is a proposed study horizon, not a theoretical threshold of intelligence. The number of completed work cycles, the diversity of task exposures, and the acquisition and evaluation budgets may be more informative than elapsed time alone.

The decomposition into M, S and P is also a simplification. Real organizational routines combine information and structure, and different systems may require more elaborate interfaces. A result from one model roster or task distribution must not be generalized to all artificial institutions.

No empirical data, benchmark results, completed experiment or claim of established novelty beyond the reviewed evidence is presented here. Appendix A supplies a prospective reference implementation specification, not validated software. Its artifact contracts, acceptance tests and sampling plan still require implementation, a pilot, a frozen protected evaluation suite, preregistration, reproducible code and resulting data to turn this proposal into a completed experimental study.

## 14. Conclusion: What Remains When the Agents Leave?

AI progress is often described through the capabilities of the newest model. That is understandable. Better models can make an enormous difference.

But the intelligence of a functioning institution cannot be understood simply by looking at its membership.

An artificial organization may learn which questions to ask first, which evidence deserves independent review, how responsibilities should be distributed, and which mistakes should never be repeated. Those practices may be stored outside the parameters of the models that originally developed them.

The interesting test is whether those practices remain useful when they are taken away from their creators, installed in another team and confronted with a genuinely unfamiliar problem.

If they do, researchers can begin to identify how much improvement is attributable to institutional configuration, how much is carried by shared knowledge, and how much emerges from their interaction. If they do not, the limitations of transfer will be equally informative.

Instead of asking only how to make individual models more capable, we should also investigate how to make their accumulated ways of working more reliable, transferable and scientifically measurable.

The most revealing question about a self-evolving artificial institution may therefore be the simplest one.

**Once every original agent is gone, what has the institution actually learned?**

---

## Appendix A. ISTP Reference Implementation Specification

This appendix is a proposed normative specification for a research implementation. It describes the behavior the system must implement; examples are synthetic, pseudocode is illustrative, and no executable system or conformance-test result is claimed. Exact technology selections, model artifacts and resource quotas must be pinned in the protocol manifest after pilot testing. The specification is intentionally vendor-neutral so another laboratory can implement it without inheriting an unexamined framework.

### A.1 System architecture and trust boundaries

| Service | Responsibility | Write authority |
|---|---|---|
| Experiment coordinator | Random assignment, task-stream scheduling, resource accounting and run lifecycle | Creates run records and immutable treatment assignments; cannot edit institutional content or evaluator data |
| Frozen model runtime | Serves the five pinned model slots and fixed reflection/verification mechanisms | Ephemeral context only; cannot write model artifacts, weights, prompts or adapters |
| Agent sandbox | Executes allowed task operations and exchanges messages according to S and P | Isolated task workspace; can submit proposed state changes, not directly install them |
| Institutional state registry | Stores typed M, S and P components, dependency manifests and immutable versions | Only an authorized admission service can advance an institutional state pointer |
| Admission and validation service | Checks proposals, treatment permissions, role interfaces, classification, safety and development validation | Can admit approved atomic transactions within the arm's change mask; cannot expand its own authority |
| Independent evaluation service | Generates protected tasks, validates transfer packages for leakage, and scores completed work | Exclusive write access to restricted task/answer stores and result ledger; no learning-state access for agents |
| Independent audit service | Verifies environment manifests, reset events, authorization, classification and artifact integrity | Read-only access to sealed experimental records; can mark violations or quarantine runs |
| Human oversight service | Stops unsafe or invalid activity, resolves predeclared administrative issues and approves rights-related decisions | May suspend or authorize only permitted administrative transitions; all actions logged |

Agent workers must not possess credentials for the state registry's commit endpoint, the checkpoint signing key, the evaluator store or the experiment assignment ledger. The coordinator and evaluator identities must be separate from agent-facing identities. Where one laboratory operates multiple services, process-level isolation, separate identities, file permissions and access logs enforce the same boundaries; labels on processes alone are insufficient.

A minimum implementation can use containerized local model inference, an isolated job runner, a transactional state-metadata database, and a content-addressed file or object store. The exact framework is not part of the scientific contribution. Correct separation of persistent state, transient work, and evaluator-only data is.

### A.2 Persistent state representation

Each component is a typed collection, not an unrestricted prompt folder. Base roles and task interfaces are initialized from a common baseline contract. Candidate changes may edit only fields allowed in the state schema.

| Component | Required record fields | Allowed active effect |
|---|---|---|
| M: knowledge record | record ID, schema version, descriptive assertion, evidence reference, scope, validity interval, confidence or uncertainty tag, source provenance and status | Retrieval into an authorized evidence context |
| S: structure record | record ID, schema version, functional role ID, permitted model slot(s), task-routing policy ID, communication edges, delegation scope and dependency references | Role binding, work distribution or routing inside the fixed authority envelope |
| P: procedure record | record ID, schema version, event/trigger ID, fixed function interface, ordered checks, required evidence, permitted exception and bounded decision outcome | A declarative check, sequence, acceptance rule or escalation using existing interfaces |

Every component has a functional baseline artifact. A component update creates a new immutable object and a new lineage reference; it does not overwrite the old object. All referenced blobs must be enumerated in the manifest, with provenance, content digests and visibility policy. Evidence references available to agents point to authorized descriptive records, not evaluator-only ledgers or raw donor private conversations.

Illustrative records follow. Identifiers name fictional development artifacts, not real software components or research results.

```json
{
  "M": {
    "schema": "istp.memory/1",
    "id": "m-interface-observation",
    "assertion": "A prior development exercise contained a downstream interface mismatch.",
    "evidence_ids": ["dev-illustration-001"],
    "scope": "software-integration",
    "validity": "context-limited",
    "status": "validated"
  },
  "S": {
    "schema": "istp.structure/1",
    "id": "s-review-assignment",
    "function_id": "reviewer",
    "allowed_model_slots": ["slot-3"],
    "routing_policy_id": "dependency-review-v1",
    "communication_edges": [["implementer", "reviewer"]]
  },
  "P": {
    "schema": "istp.procedure/1",
    "id": "p-interface-check",
    "trigger_id": "interface-change-proposed",
    "function_id": "reviewer",
    "checks": ["compare-public-contract", "inspect-current-test-evidence"],
    "outcome_policy_id": "hold-until-required-evidence",
    "exceptions": []
  }
}
```

This example shows the semantic separation. A full record must additionally include the required provenance, validity and dependency fields in the implementation schema. Function IDs and policy IDs resolve to the fixed, allowlisted runtime interface; they are not arbitrary code generated by agents. The external safety gate remains authoritative even if a P rule does not request it. Reassigning the reviewer in S does not rewrite the P rule.

Raw deliberation traces, working directories and the private agent history are archived for authorized auditors outside the transferable registry. A derived search index is rebuilt deterministically from the designated M records using the fixed encoder and index configuration. It may not retrieve extra artifacts beyond the authorized corpus. A rebuild, including index metadata, must be logged rather than used as a new opportunity to learn or augment information.

### A.3 Immutable objects, manifests and versioned snapshots

Use a transactional metadata ledger and an immutable object store. Canonicalize JSON metadata before computing a SHA-256 digest; the JSON Canonicalization Scheme in RFC 8785 offers a reproducible serialization convention [34]. Compute digests directly for binary artifacts. A digest identifies bytes, not the truth or validity of their content.

Each institutional snapshot manifest must contain, at minimum:

- A schema version and lineage ID, checkpoint ID, parent manifest digest, acquisition group, and work-cycle/time counters.
- The ordered digests of the active M, S and P component roots, their baseline roots, dependency declarations and approved visibility rules.
- The exact model/runtime environment manifest digest, permitted tool-interface version and governance-policy digest.
- The approved-change ledger commitment, classification disposition, and provenance references.
- The applicable development and evaluation resource policy IDs, with a sealed resource ledger digest.

The exported transfer manifest contains the permitted component roots and their required approved blobs, plus non-secret provenance sufficient for validation. It excludes private histories, raw donor task workspaces, model weights, credentials, protected tasks, evaluator logs, hidden labels and unauthorized source code. Audit evidence that may not be delivered to an agent is committed by digest and stored separately. A payload cannot acquire extra access rights merely because it refers to a record.

In the proposed implementation the snapshot manifest is content-addressed and authenticated by an authorized coordinator key outside the agent sandbox. A signature and append-only event chain assist integrity auditing, but they do not prove that the classification was correct or the source evidence true. Store previous snapshots and all ledger events in write-protected storage available to independent auditors.

### A.4 State admission, permissions and rollback

For each development arm, the coordinator issues a signed change-mask policy: L0 permits no persistent changes, L1 permits M, L2 permits S and P, and L3 permits M, S and P. The mask is checked against every atom of every compound proposal; a disallowed atom cannot be smuggled through an allowed transaction.

The admission service must process proposals as follows.

1. Authenticate the proposer, validate its lineage membership, verify the expected parent snapshot, and reject malformed or duplicate requests.
2. Parse the proposed change against the typed schema and independent classification protocol in Section 5.
3. Enforce the change mask, stable interfaces, permission invariants, dependency validity and information-scope restrictions.
4. Execute the candidate in a sandbox using development-only validation tasks and the registered resource allowance. Capture evidence and regression checks.
5. Apply the fixed admission decision rule. Reject, quarantine, or accept the candidate with a reason; retain failed proposals in the audit ledger.
6. On acceptance, store all new blobs and a manifest, verify their digests, then atomically compare-and-swap the active snapshot pointer from the expected parent to the new manifest. Reject stale concurrent updates. Compound proposals that require joint activation must either commit together or remain inactive.

Only admitted state is visible across work cycles. Temporary in-task observations remain isolated; they enter the transferable state only through a permitted admission transaction. An organization cannot vote itself additional credentials, disable evaluation isolation, or remove mandatory safety controls. The model never writes directly into the state database.

Rollback is a separate authorized transaction that points the institution to a previously verified snapshot. It records the reason, source and destination digests, outstanding task disposition, and resource expenditure. A rollback restores the institutional package and its deterministic derived indexes; it does not magically undo unrelated actions in an external world. The confirmatory study therefore uses resettable task sandboxes and restores the working world from a separate approved initial-world snapshot. Rollback and restoration occur at task boundaries unless an explicitly registered lifecycle experiment specifies otherwise.

A crash during admission must leave either the prior valid pointer or the fully validated new pointer active. Partially committed compound changes are invalid; restart recovers from the transactional ledger and reports the incident.

### A.5 Freezing and attesting the execution environment

A reproducible environment manifest specifies all five pinned model artifacts, including tokenizer files, any quantization format and adapters (if present at baseline), model hashes, inference-engine build, numerical precision, decoding parameters and context limits. The reflection and verification model artifacts, immutable base prompts, tool adapters, action limits, parser, policy interpreter, retrieval encoder, and evaluator implementation are equally subject to pinning. Where applicable it records the container image digest, operating system and dependencies, hardware class, driver/runtime versions, environment variables affecting execution, tool data snapshots, initial world digest, random-seed schedule and network policy.

Before every assigned evaluation run:

- Compare the actual environment manifest and model files against the frozen experiment manifest; fail closed on mismatches affecting the treatment comparison.
- Provision the same initial world, tools, role-slot count, budget envelope, and authorized data access across conditions.
- Initialize fresh agent processes with empty private memory, conversation state, local filesystem overlays, cached completions, hidden commitments and task-specific working state.
- Load only the assigned, verified component package. Rebuild derived indexes from authorized state and check the rendered role interfaces and activated rules.
- Confirm that there is no learning-state write path during evaluation, apart from ephemeral per-task actions. A recipient may use its task context while solving the task but cannot persist that experience to subsequent evaluations.
- Log the assigned and actual model, harness, state, world, seed and resource-policy digests before delivering the task.

Paired seeds and equivalent environment manifests improve reproducibility. Hardware and stochastic model execution can still diverge; the protocol does not assume bitwise-identical completions. It aims for reproducible treatment assignment, state reconstruction and statistically comparable outcome distributions. Disclose unavoidable hardware and runtime differences and assess them before treating results as evidence.

### A.6 Transfer execution and clean reconstruction

For donor checkpoint d and treatment vector b = (m,s,p), the coordinator selects each component root from the donor snapshot if the corresponding bit is one; otherwise it selects the registered baseline root. The evaluator's preflight service verifies references, compatibility, the fixed environment manifest and the permitted payload.

The following pseudocode describes the intended control flow. It is not a runnable implementation.

```text
for lineage in randomized_development_lineages:
    initialize(lineage, frozen_environment, baseline_state)
    for work_cycle in matched_acquisition_stream:
        run_development_task(lineage, work_cycle, allowed_budget)
        proposals = collect_typed_proposals(lineage)
        classify_validate_and_admit(proposals, lineage.change_mask)
        checkpoint_if_scheduled(lineage)

freeze_all_final_state_manifests()
protected_panel = independent_evaluator.generate_private_tasks()
for donor_checkpoint in registered_primary_donor_set:
    candidates = compose_all_8_packages(donor_checkpoint, baseline_state)
    preflight = validate_and_audit(candidates, protected_panel)
    record_all_preflight_outcomes(preflight)

    for assignment in randomized_task_and_treatment_blocks:
        package = candidates[assignment.treatment]
        if package_is_inadmissible(package):
            record_failed_or_quarantined_assignment(assignment)
            continue

        recipient = create_fresh_sandbox(
            environment=frozen_environment,
            model_slots=frozen_model_roster,
            world=registered_initial_world(assignment.task),
            seed=assignment.seed
        )
        verify_empty_private_state(recipient)
        load_read_only_verified_package(recipient, package)
        attest_environment_and_treatment(recipient, assignment)
        output = execute_with_fixed_budget(recipient, assignment.task)
        submit_sealed_output_to_independent_evaluator(output)
        destroy_recipient_and_record_usage(recipient)

run_registered_removal_restoration_and_sham_tests()
analyze_registered_contrasts_after_data_lock()
publish_outcomes_failures_manifest_and_reproducibility_record()
```

The removal–restoration diagnostic uses the same composition and loading pipeline, substituting the designated baseline root and then the original archived digest on a fresh replica. All other component digests must match. The sham transaction loads the unchanged root via the same path. Do not copy the donor's working world or a previous recipient's workspace. The evaluation service delivers the identical task input to each matched recipient only when execution begins. Its answers and accept/reject judgments remain on the evaluator side.

### A.7 Required audit receipts and conformance tests

Each evaluation produces a sealed record with run and lineage IDs; development arm and transfer condition; checkpoint and component digests; environment, world and task manifest IDs; model-slot assignments; recipient reset attestation; seed; evaluator verdict; timeout or failure code; resource measurements; and authorized human interventions. Agent-facing participants may see ordinary task feedback only within their registered acquisition condition, not confirmatory verdicts.

Before any main-study experiment, the implementation must pass a conformance suite. These are acceptance criteria for future software, not reported test results.

| Test | Required behavior |
|---|---|
| Schema and classification boundary | Reject a rule inside M, an unauthorized role binding in P, and undeclared task-specific answer-bearing payload; log the classification disposition. Semantic cases require independent audit in addition to automated validation. |
| Assigned-arm enforcement | Reject updates outside the L0–L3 mask, including mixed compound proposals. |
| Capability containment | Deny agents direct registry writes, evaluator-store reads, credential escalation, new tools and changes to mandatory verification policy. |
| Snapshot round trip | Export and reconstruct a checkpoint, verify the same component digests and derived interface declarations, and compare the logical active configuration. |
| Eight-way composition | Validate every registered component combination on an independently frozen fixture; record incompatible combinations without fallback. |
| Complete reset | Fresh recipients do not recover private donor records or prior-run canaries; inspect sandbox overlays, memory and cache state. |
| Environment mismatch | Refuse evaluation if a required model, harness, policy or tool digest differs from the frozen manifest. |
| Leakage isolation | Attempt controlled reads of evaluator-only fixtures and verify denial; confirm evaluation outputs are not in learning-state stores. |
| Removal/restoration and sham | Verify that only the targeted component digest changes, then that restored and sham snapshots reproduce the intact manifest's active component roots. |
| Concurrent admission and crash recovery | Simulate conflicting commits and interrupted writes; no partial manifest becomes active. |
| Read-only recipient state | Attempts to write persistent M/S/P or send evaluation feedback to donor state are rejected and logged. |
| Budget integrity | Account for execution, adaptation, retries, verification and human review; stop at registered ceilings without silent additional resources. |
| Independent replay | A second authorized runner reconstructs an assigned configuration from released manifests and produces comparable outcome records under the registered stochastic protocol. |

Passing these tests would demonstrate that the experimental treatments were instantiated as specified. It would not by itself establish the central performance hypothesis.

### A.8 Minimum release package and implementation status

For a reproducible completed study, publish the schemas and codebook, baseline artifacts, container/environment manifests, permitted task-interface definitions, randomized assignments and seed-generation procedure, registered analysis plan and code, documented admission rules, checkpoints, package composition receipts, aggregate and per-run results where legally and ethically shareable, rejected proposals, failure records and resource accounting. Protected answers must only be released once doing so no longer compromises intended evaluation, or be provided through authorized independent verification.

The release must include a manifest linking each reported result to its lineage, package, environment and task identifiers. Sensitive content may be withheld where justified, but limitations on reproducibility must be explicit. Model redistribution must comply with its license; otherwise provide identifiers, digests and reproducible acquisition instructions.

There is no code release or completed ISTP conformance suite associated with this conceptual manuscript. The appendix specifies a reference architecture and acceptance criteria that a research team could implement and register. It does not substitute for implementation, independently validated run records or empirical results.

---

## References

The following sources include peer-reviewed publications, conference papers, public preprints and explicitly identified exploratory research. Reported findings are attributed to their original authors; they have not been independently reproduced for this article.

1. Levitt, B., & March, J. G. (1988). [Organizational Learning](https://doi.org/10.1146/annurev.so.14.080188.001535). *Annual Review of Sociology*, 14, 319–338.
2. March, J. G. (1991). [Exploration and Exploitation in Organizational Learning](https://doi.org/10.1287/orsc.2.1.71). *Organization Science*, 2(1), 71–87.
3. Carley, K. M. (1992). [Organizational Learning and Personnel Turnover](https://doi.org/10.1287/orsc.3.1.20). *Organization Science*, 3(1), 20–46.
4. Carley, K. M. (1997). [Organizational Adaptation](https://doi.org/10.1023/A:1018963630536). *Annals of Operations Research*, 75, 25–47.
5. Argote, L., Beckman, S. L., & Epple, D. (1990). [The Persistence and Transfer of Learning in Industrial Settings](https://doi.org/10.1287/mnsc.36.2.140). *Management Science*, 36(2), 140–154.
6. Argote, L., & Guo, J. M. (2016). [Routines and Transactive Memory Systems: Creating, Coordinating, Retaining, and Transferring Knowledge in Organizations](https://doi.org/10.1016/j.riob.2016.10.002). *Research in Organizational Behavior*, 36, 65–84.
7. Woolley, A. W., Chabris, C. F., Pentland, A., Hashmi, N., & Malone, T. W. (2010). [Evidence for a Collective Intelligence Factor in the Performance of Human Groups](https://doi.org/10.1126/science.1193147). *Science*, 330(6004), 686–688.
8. Zhou, Z., et al. (2026). [Identifying Collective Intelligence Factor in LLM Agent Groups for Generalizable Multi-Agent System Design](https://aclanthology.org/2026.findings-acl.624/). Findings of ACL 2026.
9. Wang, T., Dong, H., Lesser, V., & Zhang, C. (2020). [ROMA: Multi-Agent Reinforcement Learning with Emergent Roles](https://proceedings.mlr.press/v119/wang20f.html). ICML.
10. Wang, T., et al. (2021). [RODE: Learning Roles to Decompose Multi-Agent Tasks](https://anuj-mahajan.github.io/files/rode.pdf). ICLR.
11. Horling, B., & Lesser, V. (2004). [A Survey of Multi-Agent Organizational Paradigms](https://doi.org/10.1017/S0269888905000317). *The Knowledge Engineering Review*, 19(4), 281–316.
12. Shinn, N., et al. (2023). [Reflexion: Language Agents with Verbal Reinforcement Learning](https://proceedings.neurips.cc/paper_files/paper/2023/hash/1b44b878bb782e6954cd888628510e90-Abstract-Conference.html). NeurIPS.
13. Hong, S., et al. (2024). [MetaGPT: Meta Programming for A Multi-Agent Collaborative Framework](https://arxiv.org/abs/2308.00352). ICLR.
14. Wang, Y., et al. (2026). [MetaGen: Self-Evolving Roles and Topologies for Multi-Agent LLM Reasoning](https://aclanthology.org/2026.findings-emnlp.2005/). Findings of EMNLP 2026.
15. Wu, S., et al. (2026). [Scaling Teams or Scaling Time? Memory Enabled Lifelong Learning in LLM Multi-Agent Systems](https://arxiv.org/abs/2604.03295). arXiv preprint.
16. Hao, Z., et al. (2026). [Evolve as a Team: Collaborative Self-Evolution for LLM-based Multi-Agent Systems](https://arxiv.org/abs/2605.29790). arXiv preprint.
17. Pappu, A., et al. (2026). [Self-Organizing Agent Teams Learn to Reason Together](https://arxiv.org/abs/2609.22682). arXiv preprint.
18. Du, H., et al. (2026). [Relic: From Multi-Agent Collaboration to Persistent Organizational Capability](https://arxiv.org/abs/2609.32965). arXiv preprint. [Author-hosted full text](https://www.hongyidu.ai/relic/paper/full.en.html).
19. Li, X., et al. (2026). [OpenDGO: Benchmarking Multi-Agent Organizations Across Diverse Application Domains](https://arxiv.org/abs/2610.17143). arXiv preprint.
20. He, L., et al. (2026). [Recursive Collective Intelligence: Emergence on an Equal-Budget Ladder in Multi-Agent LLM Systems](https://arxiv.org/abs/2611.32606). arXiv preprint.
21. Belikova, J., et al. (2026). [Managing Procedural Memory in LLM Agents: Control, Adaptation, and Evaluation](https://arxiv.org/abs/2606.23127). arXiv preprint.
22. Wei, H., et al. (2026). [OfficeTown: Generative Organizations for Evolving Agent Intelligence](https://arxiv.org/abs/2610.23194). arXiv preprint.
23. Yang, C., et al. (2026). [Organizational AGI: From Autonomous Agents to Self-Evolving Organizations](https://arxiv.org/abs/2612.31967v2). arXiv preprint, version 2, December 24, 2026.
24. Hudgins, P. (2026). [Convergent Properties of Evolving Multiagent Institutions](https://github.com/pjhudgins/emi-survey). Exploratory repository-based survey, version 1.0.7.
25. Soons, L. J. (2026). [Agentic Institutions: Organisational Memory, Correction and Continuity Across Successive AI Agents](https://doi.org/10.5281/zenodo.25339801). Conceptual preprint, version 0.5. [Author-hosted full text](https://agenticinstitutions.com/papers/agentic-institutions/).
26. Morris, M. R., et al. (2024). [Position: Levels of AGI for Operationalizing Progress on the Path to AGI](https://proceedings.mlr.press/v235/morris24b.html). ICML.
27. Cemri, M., et al. (2025). [Why Do Multi-Agent LLM Systems Fail?](https://proceedings.neurips.cc/paper_files/paper/2025/hash/b1041e52d3be19f0a9bc491657488e4a-Abstract-Datasets_and_Benchmarks_Track.html). NeurIPS.
28. Zhu, J., et al. (2026). [Your Agents Are Aging Too: Agent Lifespan Engineering for Deployed Systems](https://arxiv.org/abs/2605.26302v2). arXiv, version 2.

29. Krippendorff, K. (2004). [Reliability in Content Analysis: Some Common Misconceptions and Recommendations](https://doi.org/10.1111/j.1468-2958.2004.tb00738.x). *Human Communication Research*, 30(3), 411–433.
30. Green, P., & MacLeod, C. J. (2016). [SIMR: an R package for power analysis of generalized linear mixed models by simulation](https://doi.org/10.1111/2041-210X.12504). *Methods in Ecology and Evolution*, 7(4), 493–498.
31. White, C., et al. (2025). [LiveBench: A Challenging, Contamination-Free LLM Benchmark](https://arxiv.org/abs/2406.19314). ICLR. [Project page](https://livebench.github.io/).
32. Deng, C., Zhao, Y., Tang, X., Gerstein, M., & Cohan, A. (2024). [Investigating Data Contamination in Modern Benchmarks for Large Language Models](https://aclanthology.org/2024.naacl-long.482/). NAACL.
33. Singh, A. K., et al. (2024). [Evaluation Data Contamination in LLMs: How Do We Measure It and (When) Does It Matter?](https://arxiv.org/abs/2411.03923). arXiv.
34. Rundgren, A., Jordan, B., & Erdtman, S. (2020). [JSON Canonicalization Scheme (JCS)](https://www.rfc-editor.org/rfc/rfc8785.html). RFC 8785.

**Research status and disclosure:** This is a conceptual manuscript and prospective research protocol. No experimental data or code has yet been produced for the proposed study. AI assistance was used in drafting and literature discovery. Findings attributed to prior studies have not been independently replicated for this article.
