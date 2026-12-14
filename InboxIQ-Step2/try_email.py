"""Interactive offline predictions. No HTTP or database writes."""
from inbox import classify, InvalidEmail

def main():
    print("InboxIQ | English, Indonesian or mixed")
    print("Type one email per line. Press Enter on an empty line to exit.")
    while True:
        try:
            text = input("\nEmail > ").strip()
            if not text:
                break
            item = classify({"body": text})
            print("Priority:", item["predicted"] or "Unclassified")
            if item["scores"]:
                print("   ".join(f"{key} {val:.1%}" for key, val in item["scores"].items()))
            if item["needs_review"]:
                print("Review this message manually.")
        except InvalidEmail as exc:
            print(exc)
        except (EOFError, KeyboardInterrupt):
            break

if __name__ == "__main__":
    main()
