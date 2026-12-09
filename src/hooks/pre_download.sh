# shellcheck shell=bash
# Sourced by the runtime before provisioning. Never exit or fail the whole boot.
klein3_preflight() {
    local requested
    requested="$(printf '%s' "${DOWNLOAD_KLEIN3:-}" | tr '[:upper:]' '[:lower:]' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    case "$requested" in
        1|true|yes|on) ;;
        *) return 0 ;;
    esac
    # The downloader uses the same explicit HF_TOKEN, never a cached login.
    export HF_TOKEN="${HF_TOKEN:-}"
    export HF_TOKEN="${HF_TOKEN#"${HF_TOKEN%%[![:space:]]*}"}"
    export HF_TOKEN="${HF_TOKEN%"${HF_TOKEN##*[![:space:]]}"}"
    if python3 "$TEMPLATE_DIR/src/gated_preflight.py" klein3; then
        echo "[Klein 3] Preflight passed; enabling models and workflows."
    else
        export DOWNLOAD_KLEIN3=false
        echo "ERROR [Klein 3]: Skipping Klein 3 downloads and workflows for this boot. Continuing template setup."
        if declare -F report_off >/dev/null; then
            report_off "Flux Klein 3" "Preflight failed; see the Klein 3 error in /workspace/comfyui.log. Accept the model license, set HF_TOKEN with gated read access, and use a ComfyUI version supporting FLUX.3. Restart to retry."
        fi
    fi
    return 0
}
klein3_preflight
unset -f klein3_preflight

# Ideogram 4.6 is gated on Hugging Face. On a missing token or a token without
# access (gated_preflight.py exit 3), drop the set and its workflows and leave
# where_is_ideogram.json in the workflows root telling the customer how to fix
# it. Any other failure (network, HF outage, old ComfyUI) drops the set without
# that note, because the note's fix would not help. The note is removed on any
# boot where it does not apply, so it never outlives the problem.
ideogram46_preflight() {
    local requested rc note=""
    requested="$(printf '%s' "${download_ideogram46:-}" | tr '[:upper:]' '[:lower:]' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    [ -n "${WORKFLOW_DIR:-}" ] && note="$WORKFLOW_DIR/where_is_ideogram.json"
    case "$requested" in
        1|true|yes|on) ;;
        *) [ -n "$note" ] && rm -f "$note"; return 0 ;;
    esac
    export HF_TOKEN="${HF_TOKEN:-}"
    export HF_TOKEN="${HF_TOKEN#"${HF_TOKEN%%[![:space:]]*}"}"
    export HF_TOKEN="${HF_TOKEN%"${HF_TOKEN##*[![:space:]]}"}"
    rc=0
    python3 "$TEMPLATE_DIR/src/gated_preflight.py" ideogram46 || rc=$?
    if [ "$rc" -eq 0 ]; then
        [ -n "$note" ] && rm -f "$note"
        echo "[Ideogram 4.6] Preflight passed; enabling models and workflows."
        return 0
    fi
    export download_ideogram46=false
    echo "ERROR [Ideogram 4.6]: Skipping Ideogram 4.6 downloads and workflows for this boot. Continuing template setup."
    if [ "$rc" -eq 3 ]; then
        if [ -n "$note" ] && mkdir -p "$WORKFLOW_DIR" && cp -f "$TEMPLATE_DIR/src/where_is_ideogram.json" "$note"; then
            echo "[Ideogram 4.6] Wrote where_is_ideogram.json to the workflows folder with setup steps."
        fi
        if declare -F report_off >/dev/null; then
            report_off "Ideogram 4.6" "Hugging Face access failed. Accept the license at https://huggingface.co/ideogram-ai/Ideogram-4.6-dev-Comfy, set HF_TOKEN to a read token from that same account, and restart the pod. Open where_is_ideogram.json for the steps."
        fi
    else
        [ -n "$note" ] && rm -f "$note"
        if declare -F report_off >/dev/null; then
            report_off "Ideogram 4.6" "Preflight failed; see the Ideogram 4.6 error in /workspace/comfyui.log. Restart to retry."
        fi
    fi
    return 0
}
ideogram46_preflight
unset -f ideogram46_preflight
