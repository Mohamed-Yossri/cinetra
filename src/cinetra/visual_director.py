"""Choose executable explanatory scenes, never silently substitute title cards."""

import re
from .visual_plan import VisualPlan


class VisualPlanningError(ValueError):
    def __init__(self, script):
        self.script = script
        super().__init__("The narration needs a complete executable visual plan")


VISUAL_BRIEF = """
Every beat MUST also include a visual_plan object:
{"kind":"scatter|feature_space|bars|orbit|wave|network|process|comparison|image|illustration|cutout|kinetic|generated",
 "focus":"overview|separate|margin|classify|transform|compare|flow|reveal",
 "labels":["short approved labels"], "actions":["first visible action","next visible change"],
 "asset_query":"", "image_prompt":"", "values":[], "illustrative":true}.
Direct actual on-screen objects changing over the narration, not paragraphs,
bullet lists, numbered cards or box-and-arrow substitutes for a physical mechanism.
Choose scatter for classification points, decision boundaries, margins or prediction;
feature_space for an illustrative radial 2D-to-3D feature transformation;
for scatter and feature_space, the first two labels name the two classes, not axes or transformations;
orbit for a body moving around a center; wave for a propagating wave;
bars only with explicit values in the narration (same number of labels and values).
These mathematical templates are labeled illustrative examples, not measured data.
Use network for connected nodes with moving signals (NOT to depict every ML model as a neural network).
Use process for an actual pipeline carrying objects through stages; comparison for 2-6 contrasting concepts.
Network/process/comparison require at least two meaningful labels from the narration.
Use image for a real-world person/place/object: a concrete 2-5 word Commons search query,
no full sentences, abstract mechanisms or request for a chart. Cutout requires a real
transparent object image; prefer image when transparency is unlikely.
Use illustration for an original conceptual picture or tangible analogy that needs no
factual photographic evidence: image_prompt must describe one coherent visible subject,
composition and objects, without text, logos, charts or equations. A local image model
creates this picture and Revideo animates its camera and labels; it is not generated video.
Use at most two locally generated illustrations in one video.
Use generated for a mechanism not covered by these recipes; the visual_prompt must
describe objects, changes, spatial relationships and 2-4 timed actions. At most four generated scenes.
Kinetic typography is for a brief opening/closing emphasis only, at most one beat in five.
Every video must include at least one explanatory visual beyond typography.
Vary scenes according to explanatory purpose, never add irrelevant stock photos for variety.
Keep headings under 8 words, labels under 40 characters and actions concise.
Do not repeat narration in text or put script sentences into image searches.
"""


def recipe_actions(kind, focus="overview"):
    """Descriptions of implemented motion, never promises from ignored prose."""
    if kind == "scatter":
        return {
            "margin": ("Reveal labeled classes and candidate boundaries", "Show the widest illustrated gap and highlight its support points"),
            "classify": ("Reveal the separating boundary", "Move new examples into the plot and show their predicted sides"),
        }.get(focus, ("Populate a feature plot with two labeled groups", "Sweep candidate boundaries and show their separation"))
    return {
        "feature_space": ("Show examples in two input dimensions", "Lift radial features into a third dimension and reveal an illustrative separating plane"),
        "bars": ("Grow bars to the approved numerical values", "Compare the categories with moving emphasis"),
        "orbit": ("Reveal a central body and orbital path", "Move an orbiting body and show its changing direction"),
        "wave": ("Reveal the wave profile", "Propagate the wave and track a moving phase"),
        "network": ("Arrange the labeled nodes and their connections", "Send visible signals between nodes and activate the receiving nodes"),
        "process": ("Arrange the labeled stages in order", "Move an illustrative object through the stages and change its state"),
        "comparison": ("Arrange labeled groups of illustrative objects", "Reorganize and emphasize the groups side by side without implying measured values"),
        "image": ("Introduce the selected licensed image", "Move across the image and reveal the approved callouts"),
        "illustration": ("Create the approved conceptual illustration locally", "Move across the illustration and reveal the approved callouts"),
        "cutout": ("Introduce the selected transparent object", "Move the object between staged positions and reveal the approved labels"),
        "kinetic": ("Introduce the approved key phrase", "Animate the phrases through a short emphasis sequence"),
    }.get(kind, ())


def known_visual(narration, subject, heading):
    """Limited deterministic recipes for identifiable mechanisms, not random art."""
    text = narration.lower()
    context = (subject + " " + narration).lower()
    svm = bool(re.search(r"\bsvm\b|support vector|hyperplane|decision boundary", context))
    if svm or re.search(r"\b(classification|classifier)\b.*\b(point|margin|boundary)", context):
        if any(term in text for term in ("kernel", "higher-dimensional", "higher dimensional", "into 3d")):
            return VisualPlan(kind="feature_space", focus="transform",
                labels=("Inner class", "Outer class", "Radial feature", "Separating plane"),
                actions=("Reveal two classes in a flat feature space", "Lift radial features and reveal a separating plane"))
        focus = ("classify" if any(word in text for word in ("new point", "unseen", "predict")) else
                 "margin" if any(word in text for word in ("margin", "nearest", "support vectors")) else
                 "separate" if any(word in text for word in ("boundary", "separate", "hyperplane")) else "overview")
        return VisualPlan(kind="scatter", focus=focus, labels=("Class A", "Class B"),
            actions={
                "classify": ("Reveal the trained boundary", "Move unseen examples into the plot and assign their classes"),
                "margin": ("Reveal the classes and separating line", "Compare candidate boundaries and highlight the nearest support vectors"),
                "separate": ("Place labeled examples in feature space", "Rotate candidate boundaries toward a separating line"),
                "overview": ("Populate the feature space with two classes", "Reveal their spatial separation and a candidate decision boundary"),
            }[focus])
    if (re.search(r"\borbit(?:s|ing|al)?\b", text) or
            re.search(r"\b(?:circle[sd]?|circling|revolv(?:e[sd]?|ing))\b.*\b(?:around|center|centre|sun|earth|planet|star)\b", text) or
            re.search(r"\b(?:path|trajectory)\b.{0,60}\baround\b.{0,40}\b(?:center|centre|sun|earth|planet|star|body)\b", text)):
        return VisualPlan(kind="orbit", focus="flow", labels=("Central body", "Orbiting body"),
                          actions=("Reveal the central body and orbital path", "Move the orbiting body and show its changing direction"))
    wave_context = re.search(r"\b(?:waves?|sound|light|signals?|oscillat\w*|vibrat\w*)\b", context)
    if ((wave_context and re.search(r"\b(?:frequency|wavelength|amplitude|oscillat(?:e[sd]?|ion|ions|ing))\b", text)) or
            (re.search(r"\bwaves?\b", text) and re.search(r"\b(?:propagat\w*|travel\w*|medium|motion|oscillat\w*|vibrat\w*)\b", text))):
        return VisualPlan(kind="wave", focus="flow", labels=("Wave", "Propagation"),
                          actions=("Draw the wave profile", "Propagate the wave and track a moving phase"))
    return None


def direct_visual(narration, subject, heading, hint):
    known = known_visual(narration, subject, heading)
    raw = hint.get("visual_plan") if isinstance(hint, dict) else None
    # Older planner responses followed the former example JSON, which omitted
    # visual_plan altogether. Recover only executable, explanatory routes from
    # those fields; a generic diagram/typography suggestion is not a scene.
    if raw is None and isinstance(hint, dict):
        labels = hint.get("labels", ())
        layout = hint.get("layout")
        if layout in {"sequence", "comparison"} and isinstance(labels, (list, tuple)) and 2 <= len(labels) <= 6:
            kind = "process" if layout == "sequence" else "comparison"
            raw = {"kind": kind, "labels": labels}
        elif hint.get("visual") in {"image", "cutout"}:
            query = hint.get("search_term", "")
            if isinstance(query, str) and 1 <= len(query.split()) <= 8 and len(query) <= 100:
                # The old cutout hint did not guarantee a transparent asset.
                raw = {"kind": "image", "asset_query": query}
    if isinstance(raw, dict):
        try:
            raw = dict(raw)
            kind = raw.get("kind")
            if kind != "generated" and recipe_actions(kind):
                # Fixed templates implement these motions regardless of prose
                # supplied by the planner. Accept omitted/malformed actions.
                raw["actions"] = recipe_actions(kind, raw.get("focus", "overview"))
            if kind in {"image", "cutout"} and not raw.get("asset_query") and isinstance(hint, dict):
                raw["asset_query"] = hint.get("search_term", "")
            plan = VisualPlan.model_validate(raw)
            if plan.kind in {"network", "process", "comparison"} and len(plan.labels) < 2:
                raise ValueError("Missing explanatory labels")
            # A classifier scene must show the mechanism actually narrated. The
            # director sometimes suggests a generic scatter plot for a kernel
            # lift, or a separation sweep when the words describe prediction.
            if known and known.kind in {"scatter", "feature_space"} and plan.kind in {"scatter", "feature_space"}:
                plan = known
            if plan.kind != "generated":
                plan = plan.model_copy(update={"actions": recipe_actions(plan.kind, plan.focus)})
            return plan
        except ValueError:
            pass
    return known
