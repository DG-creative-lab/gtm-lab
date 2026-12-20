"""Offline routing. Live tool selection belongs to the model."""

import re

from .discovery import supported


def route(study, question, observations, previous=None):
    q = question.text.casefold()
    used = {o["tool"] for o in observations}
    coverage_request = re.search(
        r"digital (?:coverage|footprint)|stockists?|in stock|availability|available|discussed|discussions?|where (?:can|do|is|are).*(?:buy|sold|sell|find|shop)|retailers?|where to buy|verify coverage",
        q,
    )
    if getattr(question, "evidence", None):
        return None if "inspect_responses" in used else "inspect_responses"
    if "campaign evidence" in q:
        # A named evidence source takes precedence over words about stock or retailers.
        source = re.search(
            r"\b(?:in|from|according to|based on|using|per|what (?:do|does|did)|show|review|inspect|open)"
            r" (?:the |our |this |saved |recorded )*"
            r"(?:(?P<coverage>digital coverage|(?:seller|retailer|merchant|listing|stock) checks?)"
            r"|(?:shopper|consumer|assistant|model|chatbot|platform) (?:responses?|answers?))\b",
            q,
        )
        if source:
            path = (
                ["discover_sources", "verify_coverage"]
                if source["coverage"]
                else ["inspect_responses"]
            )
            return next((tool for tool in path if tool not in used), None)
        response_request = re.search(
            r"\b(?:inspect|show|review|open|what (?:does|did)) (?:the |our |saved )*campaign evidence\b"
            r"|\b(?:what|which) [^.!?;]*?\b(?:"
            r"(?:do|does|did) (?:the )?(?:saved |shopper |assistant )*"
            r"(?:shoppers?|assistants?|models?|chatbots?|answers?|responses?) "
            r"(?:previously )?(?:say|mention|recommend|report|list)"
            r"|(?:is|are|was|were) (?:first |explicitly )?(?:recommended|mentioned))\b"
            r"|\baccording to (?:the )?(?:saved |shopper |assistant )*"
            r"(?:shoppers?|assistants?|models?|chatbots?|answers?|responses?)\b",
            q,
        )
        seller_request = re.search(
            r"\b(?:where (?:can|could|do|is|are).*\b(?:buy|sold|sell|find|shop|order)"
            r"|where to (?:buy|order)|(?:which|what) (?:reviewed |approved |local )*"
            r"(?:retailers?|stockists?|sellers?)\b.*\b"
            r"(?:carry|stocks?|sells?|ships?|delivers?|in stock|out of stock|availability|available|delivered price|order options|we (?:name|feature))"
            r"|(?:find|identify) (?:the )?stockists?"
            r"|who (?:stocks|sells)|(?:is|are) .*\b(?:in stock|available)"
            r"|(?:check|verify|compare) (?:the )?(?:stock|availability|digital coverage))\b",
            q,
        )
        path = (
            ["discover_sources", "verify_coverage"]
            if seller_request and not response_request
            else ["inspect_responses"]
        )
        return next((tool for tool in path if tool not in used), None)
    if re.search(
        r"where (?:did|does|is|are) (?:this|the|our|these) (?:data|evidence|results|findings) (?:come |coming )?from|(?:openrouter|web) (?:search results?|experiment)|copy simulation",
        q,
    ):
        return None if "inspect_responses" in used else "inspect_responses"
    compare = supported(study.data.brief)
    # Scope qualifiers come from this project's brief, never from arbitrary request text.
    scopes = [
        re.escape(value.strip().casefold())
        for key in ("brand", "market")
        if isinstance((value := study.data.brief.get(key)), str) and value.strip()
    ]
    scope = "(?:" + "|".join(scopes) + ")" if scopes else r"(?!)"
    # Explicit query generation and campaign orchestration retain their established
    # routing precedence even when the request names one of the newer studies.
    established_action = re.search(
        r"orchestrat\w*.*campaign|campaign orchestration|\bcampaign\s+end.to.end\b|brief to (?:a |the )?decision",
        q,
    ) or re.match(
        r"(?:(?:please|can you|could you|would you|will you|help me)\s+)*"
        r"(?:generate|draft|write|create|suggest|prepare)\s+"
        r"(?:(?:a|an|the|some|few|several|new|short|small|\d+)\s+)*"
        r"(?:(?:list|set|batch|series|handful|pair)\s+of\s+)?"
        r"(?:(?:realistic|sample|unbranded|cross[ -]platform|shopper|shopping|new)\s+)*"
        r"(?:queries|questions|prompts)\b",
        q.strip(),
    )
    if not established_action:
        if re.search(
            r"shopper occasions?|shopping occasion(?:s| replay)|first grind blend|occasion.{0,35}(?:attribute|blend|flavour)|(?:blend|flavou?r|intensity|rave).{0,50}(?:occasion|after[- ]dinner|morning)|(?:after[- ]dinner|morning).{0,50}(?:blend|flavou?r|intensity|rave)",
            q,
        ):
            return None if "analyse_shopper_occasions" in used else "analyse_shopper_occasions"
        if re.search(
            r"product content|content (?:and recommendation )?experiments?|occasion (?:test|study|experiment|results)|(?:after[- ]dinner|neutral prompt|certification prominence|purchase clarity).*(?:test|study|experiment|impact|compare)|(?:test|compar\w*|experiment).*(?:after[- ]dinner|certification prominence|purchase clarity|one.off terms)",
            q,
        ):
            return None if "test_product_content" in used else "test_product_content"
        if re.search(
            r"variant[- ]specific (?:product )?(?:representation|citations?)|citation optimi[sz]|(?:optimi[sz]|improv|exact|variant).*citations?|shared (?:links?|citations?).*(?:exact|variant)",
            q,
        ) or (
            study
            and study.data.replication
            and re.search(r"\btorri[eé]\b", q)
            and re.search(r"rank|always|first|top|compost|citation|benchmark", q)
        ):
            return None if "optimise_variant_citations" in used else "optimise_variant_citations"
        if re.search(r"(?:commercial|business|campaign) impact", q) or (
            re.search(r"how many|before and after|impact|uplift|campaign recommendation", q)
            and re.search(r"correct blend|right blend|landings?|blend repair|fix|decaf links?", q)
        ):
            return None if "estimate_commercial_impact" in used else "estimate_commercial_impact"
        if re.search(
            r"regression (?:validation|test|check)|intervention design and regression", q
        ) or (
            re.search(r"\b(?:fix\w*|repair\w*|regressions?|patch\w*|without breaking)\b", q)
            and re.search(r"blend|storefront|decaf|variant|selector|saved preference", q)
        ):
            return None if "validate_blend_repair" in used else "validate_blend_repair"
        if re.search(
            r"storefront diagnos|(?:root[- ]cause|local reproduc|reproduc\w*|why|diagnos\w*|debug|trace).*(?:blend|storefront|regular house|variant link|decaf link|selector)|(?:storefront|blend|variant|selector).*?(?:root[- ]cause|local reproduc)",
            q,
        ):
            return None if "diagnose_storefront" in used else "diagnose_storefront"
        if (
            study
            and study.data.replication
            and re.search(
                r"hypothes\w* validation|validat\w*.*hypothes|experiment selection|(?:choose|select|which|next).*experiment|variant landing|(?:decaf|blend|variant|link|selector).*?(?:open|land|correct|display|select)|(?:verify|check|validate|test).*?(?:blend|selector|destination|landing|variant link)",
                q,
            )
        ):
            return None if "select_experiment" in used else "select_experiment"
        if re.search(
            r"(?:reassess|re-score|rescore).*?(?:platform|recommendation|variant|catalog|replicat|listing)|reconcil\w*.*(?:platform|variant|catalog|recommendation)|cross.platform.*(?:evidence reconciliation|hypothes)|(?:new|updated|discovered) (?:grind )?variants?",
            q,
        ) or (
            study
            and study.data.replication
            and re.search(r"hypothes|catalog(?:ue)? (?:change|update)|reconcil|reassess|rescore", q)
        ):
            return None if "reconcile_recommendations" in used else "reconcile_recommendations"
        if re.search(
            r"\breplication\b|repeatability|repeatable|counterbalanc|confidence intervals?|paired rounds?|(?:confidence|stable|stability|reliab\w*|replicate|repeat)\b.*(?:recommendations?|platforms?|preferences?|experiment)|(?:recommendations?|platforms?|preference).*(?:confidence|stable|stability|reliable|repeatable)",
            q,
        ) and not re.search(r"\bucp\b|retrieval simulation|retailer confidence", q):
            return None if "assess_replication" in used else "assess_replication"
    if re.search(
        r"orchestrat\w*.*campaign|campaign orchestration|\bcampaign\s+end.to.end\b|brief to (?:a |the )?decision",
        q,
    ):
        path = ["orchestrate_campaign"]
    elif re.search(
        r"\bcampaign decisions?\b|\bstaging (?:plan|brief|approval|status|results?|outcome|test)\b|"
        r"\b(?:approval|decision) status\b",
        q,
    ):
        path = ["review_campaign_decision"]
    elif (
        compare
        and re.search(r"\bhypothes[ie]s\b", q)
        and re.search(
            r"\b(?:should|could|can|shall) (?:we|i) (?:test|try|prioriti[sz]e|rank)\b|"
            r"\bhypothes[ie]s (?:to test|to prioritise|to prioritize|to rank)\b|"
            r"^(?:please )?(?:prioriti[sz]e|rank|propose|suggest)\b|"
            r"\btestable hypothes[ie]s\b.*\bfollow from\b",
            q,
        )
    ):
        path = ["propose_hypotheses"]
    elif re.search(
        r"\b(?:simulat\w*|compar\w*|prioriti[sz]\w*|rank\w*)\b.*?\binterventions?\b|"
        r"\binterventions?\b.*?\b(?:should (?:we|i) test|to test|impact simulation)\b|"
        r"^(?!.*\bretrieval[- ](?:replay|simulation)\b).*\b(?:simulat\w*|compar\w*|estimat\w*)\b.*?\bimpact\b.*?\b(?:variant|link|retrieval|catalogue|storefront)\b|"
        r"\bintervention impact\b|\bimpact simulation\b",
        q,
    ):
        path = ["simulate_interventions"]
    elif re.search(
        r"(?:simulat\w*|model|what if).*?(?:storefront|decaf link|blend select)|(?:storefront|blend selection|decaf link).*?(?:simulat\w*|saved (?:blend|preference)|counterfactual)",
        q,
    ):
        path = ["simulate_storefront"]
    elif re.fullmatch(
        r"(?:(?:(?:can|could|would) you |please )?"
        r"(?:review|assess|analyse|analyze|run|show) (?:the |our )?"
        r"|(?:give|show) me (?:a |the )?)?"
        rf"(?:(?:full|whole|entire) (?:{scope} )?campaign(?: review)?|"
        r"campaign (?:review|workflow))"
        rf"(?:(?: for| in) (?:the )?{scope}(?: market)?)*"
        r"(?: for me| and (?:tell me|explain) what (?:to do|comes) next)?[.?!]?",
        q.strip(),
    ):
        path = ["orchestrate_campaign"]
    elif compare and (
        re.search(r"\b(?:retrieval|candidate|panel) coverage\b", q)
        or (
            re.search(
                r"\b(?:expand(?:ing|ed)?|larger|widen(?:ing|ed)?|wider|grow(?:ing)?)\b"
                r".{0,35}\b(?:catalog(?:ue)?|panel)\b",
                q,
            )
            and re.search(r"\b(?:predict\w*|forecasts?|coverage|ranking)\b", q)
        )
    ):
        path = ["discover_candidates", "compare_candidate_coverage"]
    elif compare and re.search(
        r"\b(?:candidate discovery|discover candidates|competitor discovery)\b|"
        r"\b(?:discover|find|identify|shortlist) (?:more |missing |potential )?"
        r"(?:new )?(?:competitors?|candidate offers|alternative brands|merchant listings)\b|"
        r"\b(?:which|what) competitors should (?:we|i) (?:track|include|shortlist)\b|"
        r"\b(?:which|what) (?:new |unreviewed )?merchant listings (?:need|require) (?:verification|review)\b",
        q,
    ):
        path = ["discover_candidates"]
    elif compare and re.search(
        r"\b(?:hold[ -]?out|simulation validation|chatgpt validation waves?|"
        r"frozen (?:strateg(?:y|ies)|forecasts?|predictions?|rules?))\b|"
        r"\bvalidat(?:e|ing) (?:the |our |this |these )?"
        r"(?:simulation|(?:chatgpt|retrieval) (?:replay|simulation|forecasts?|predictions?))\b",
        q,
    ):
        path = ["validate_simulation"]
    elif compare and (
        re.search(
            r"\bretrieval[- ](?:replay|simulation)\b|"
            r"\b(?:simulate|replay) (?:the |a |both )?(?:reviewed |observed )?"
            r"(?:(?:chatgpt|assistant) (?:search )?)?(?:retrieval|shortlists?)\b",
            q,
        )
        or (
            re.search(r"\b(?:ranking|retrieval) (?:rules?|strateg(?:y|ies)|models?)\b", q)
            and re.search(r"\b(?:compar(?:e|ing|ison)|reproduc\w*|replicat\w*|closest)\b", q)
            and re.search(r"\b(?:chatgpt|assistants?|shortlists?)\b", q)
        )
    ):
        path = ["simulate_retrieval"]
    elif compare and (
        re.search(r"\b(?:shopper[- ]intent|query[- ]transformations?) (?:experiment|report)\b", q)
        or re.fullmatch(r"(?:(?:show|discuss) (?:the )?)?shopper[- ]intent[.?!]?", q.strip())
    ):
        path = ["interpret_shopper_intent"]
    elif compare and (
        re.search(
            r"\b(?:catalog(?:ue)? (?:discoverability|experiment)|compare discoverability|"
            r"discoverability experiment|compost(?:ability|ing) experiment)\b",
            q,
        )
        or (
            re.search(r"\bcompost(?:ability|ing)(?: preference)?\b", q)
            and (
                (
                    re.search(r"\bcompar(?:e|ing|ison)\b", q)
                    and re.search(r"\bucp\b", q)
                    and re.search(r"\bchatgpt\b", q)
                )
                or (
                    re.search(r"\b(?:ucp|catalog(?:ue)?)\b", q)
                    and re.search(r"\b(?:change[ds]?|effect|impact)\b", q)
                    and re.search(r"\b(?:discovery|discoverability|rank(?:ing)?s?|positions?)\b", q)
                )
            )
        )
        or (
            re.search(
                r"\b(?:ucp|catalog(?:ue)? (?:search(?:es)?|quer(?:y|ies)|prompts?)|"
                r"grind(?:['’]s)? catalog(?:ue)?)\b",
                q,
            )
            and (
                re.search(
                    r"\bpaired (?:grind )?(?:ucp |catalog(?:ue)? )?"
                    r"(?:search(?:es)?|quer(?:y|ies)|prompts?)\b",
                    q,
                )
                or (
                    re.search(r"\bsame (?:shopper )?(?:prompts|queries)\b", q)
                    and re.search(r"\b(?:compar(?:e|ing|ison)|experiment|test(?:ing)?)\b", q)
                )
            )
        )
    ):
        path = ["compare_discoverability"]
    elif compare and (
        (
            re.search(r"\bshopper[- ]intent\b", q)
            and re.search(r"\bquery[- ]transformations?\b", q)
            and re.search(r"\bucp\b", q)
        )
        or (
            re.search(
                r"\b(?:ucp (?:catalog(?:ue)?|search(?:es)?|results?)|"
                r"grind(?:['’]s)? catalog(?:ue)?|catalog(?:ue)? search(?:es)?|"
                r"(?:query|rewrite|search) experiment)\b",
                q,
            )
            and re.search(
                r"\b(?:shopper[- ]intent|intent interpretation|query[- ](?:transform|rewrit|expansion)|"
                r"(?:shorten|rewrit|transform|rephras).*(?:quer|search|prompt|question)|"
                r"(?:lost|dropped|omitted) (?:constraints|requirements)|pods (?:vs|versus) capsules)",
                q,
            )
        )
    ):
        path = ["interpret_shopper_intent"]
    elif compare and re.search(
        r"\b(?:ucp|mcp|get_product|lookup_catalog|search_catalog)\b|commerce protocols?|agent[- ]facing catalog|catalog(?:ue)? (?:protocol|lookup|search)|what (?:can|do) (?:ai )?agents (?:see|retrieve)|product data .*available to (?:the )?agents",
        q,
    ):
        path = ["inspect_commerce_protocols"]
    elif compare and re.search(
        r"(?:controlled |blend |variant )?landing (?:test|check|experiment|result|validation)|merchant (?:readiness|feeds?|cent(?:er|re))|product (?:representation|data|feeds?|markup|schema)|structured (?:product )?data|json[- ]?ld|variant urls?|visible (?:blend|selection)|blend selector|merchant exports?|canonical|buy links?|feed (?:audit|export|comparison|checks?)",
        q,
    ):
        path = ["inspect_merchant_readiness"]
    elif compare and (
        re.search(
            r"^(?:which|what).*?(?:experiments?|tests?) (?:first|next|to run)[.?!]?$|"
            r"^(?:which|what) (?:experiments?|tests?) should we run (?:first|next)[.?!]?$|"
            r"^(?:prioriti[sz]e|rank) (?:our |the )?(?:experiments?|tests?)[.?!]?$|"
            r"^(?:experiment|test) prioriti[sz]ation[.?!]?$|"
            r"what (?:else )?(?:can|should|could) we test[.?!]?$",
            q,
        )
        or (
            re.search(r"\b(?:test(?:s|ing|able)?|hypothes[ie]s|experiments?)\b", q)
            and re.search(
                r"\b(?:torri[eé]|competitors?|reviewed product links|"
                r"variant[- ](?:specific|links?|landings?)|wrong[- ]blend)\b",
                q,
            )
        )
    ):
        path = ["propose_hypotheses"]
    elif compare and re.search(
        r"\btorri[eé]\b|competitor intelligence|compare competitors|why .*(?:recommended first|first pick|win the shortlist)",
        q,
    ):
        path = ["compare_competitors"]
    elif re.match(
        r"(?:(?:please|can you|could you|would you|will you|help me)\s+)*"
        r"(?:generate|draft|write|create|suggest|prepare)\s+"
        r"(?:(?:a|an|the|some|few|several|new|short|small|\d+)\s+)*"
        r"(?:(?:list|set|batch|series|handful|pair)\s+of\s+)?"
        r"(?:(?:realistic|sample|unbranded|cross[ -]platform|shopper|shopping|new)\s+)*"
        r"(?:queries|questions|prompts)\b",
        q.strip(),
    ):
        path = ["generate_queries"]
    elif not re.search(r"\bucp\b|catalog(?:ue)? (?:discoverability|experiment)", q) and (
        re.search(
            r"\b(?:cross[ -]platform (?:recommendations?|shortlists?)|"
            r"compar(?:e|ing) (?:the |reviewed |platform |ai )*recommendations?)\b",
            q,
        )
        or (
            re.search(r"\b(?:recommendations?|shortlists?|picks?)\b", q)
            and (
                re.search(r"\bacross (?:all |the |three |ai )*(?:platforms|assistants)\b", q)
                or sum(name in q for name in ("chatgpt", "muse", "google")) >= 2
            )
        )
    ):
        path = ["compare_recommendations"]
    elif re.search(
        r"generate (?:realistic |some |unbranded )?(?:shopper |shopping )?(?:queries|questions|prompts)|shopper queries|realistic shopper|question variants",
        q,
    ):
        path = ["generate_queries"]
    elif re.search(
        r"(?:inspect|match|review|analyse|analyze) (?:our |the |collected |reviewed )*(?:ai |platform |shopper )?(?:responses|answers)|response matches|matched recommendations|re-?(?:match|evaluate) .*?(?:catalogue|matches|responses|recommendations)|new (?:product |catalogue )?(?:links|destinations)",
        q,
    ):
        path = ["inspect_responses"]
    elif re.search(
        r"same (?:retail |exact )?(?:product|pack|pods?|item|blend|sku)|barcodes?|gtins?|product (?:matching|identity|entities)|compare (?:the )?(?:products|blends|packs|waitrose|ocado|peeko)|entity resolution|house (?:decaf )?(?:and|vs|versus) dark|pack sizes?|(?:waitrose|ocado|peeko).*?(?:same|identical|match|versus| vs )|compare.*?(?:house|dark) decaf",
        q,
    ):
        path = ["resolve_products"]
    elif (
        previous
        and (
            compare
            or previous["last_tool"]
            not in {
                "compare_competitors",
                "propose_hypotheses",
                "inspect_merchant_readiness",
                "inspect_commerce_protocols",
                "compare_discoverability",
                "interpret_shopper_intent",
                "simulate_retrieval",
                "validate_simulation",
                "discover_candidates",
                "compare_candidate_coverage",
            }
        )
        and re.search(r"^(same|repeat|again|what about|and for)\b", q)
    ):
        path = [previous["last_tool"]]
    elif re.search(r"discover sources|search queries|find sources|research queries", q):
        path = ["discover_sources"]
    elif coverage_request:
        path = ["discover_sources", "verify_coverage"]
    elif re.search(
        r"campaign plan|plan (?:a |the |our )?(?:campaign|study|visibility)|execution plan|improve (?:ai )?visibility",
        q,
    ):
        path = ["plan_campaign"]
    elif re.search(
        r"\b(?:show|open|review|summari[sz]e|explain|discuss) (?:the |our |this )?(?:saved |latest |completed |offer )?investigation\b|"
        r"\binvestigation (?:findings|report|results|hypothesis)\b",
        q,
    ) and any(r.get("investigation", {}).get("status") == "complete" for r in study.experiments):
        path = ["inspect_responses"]
    elif re.search(
        r"research (?:scope|inputs|requirements)|client (?:documents?|notes)|knowledge base|brief (?:conflicts?|gaps?)|what (?:do we|does the agent) need to (?:know|research)",
        q,
    ):
        path = ["resolve_research_scope"]
    elif re.search(
        r"brand profile|commercial polic|catalogue (?:entry|details)|approved (?:research )?sources|saved product|product facts",
        q,
    ):
        path = ["check_sources"]
    elif re.search(r"retest|measure the change|next steps?", q):
        path = ["inspect_coverage", "test_copy", "plan_retest"]
    elif re.search(r"next|collect|capture|prompt", q):
        path = ["inspect_coverage", "next_capture"]
    elif re.search(r"compet|winner|offer|cheap|price|wins?|winning|alternative", q):
        path = ["compare_offers"]
    elif re.search(r"source|evidence|accurate|understand|polic|document|guideline", q):
        path = ["check_sources"]
    elif re.search(r"brief|objective|audience|campaign", q):
        path = ["read_brief"]
    elif re.search(r"coverage|often|appear|recommend|visible|visibility|find|show up", q):
        path = ["inspect_coverage"]
    elif re.search(r"copy|summary|wording|edit|simulat|test|change|fit|listing", q) or any(
        alias.casefold() in q
        for p in study.data.profiles.values()
        for alias in [p.label, *p.aliases]
    ):
        path = ["check_sources", "test_copy"]
    else:
        path = ["read_brief"]
    return next((item for item in path if item not in used), None)
