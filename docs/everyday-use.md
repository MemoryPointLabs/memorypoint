# Working with Memory Point

After the [quick start](../README.md#quick-start), try a real task in your
project. Pick a decision a new colleague could reasonably get wrong by
reading the code alone.

## Open the project editor

Run `memorypoint` from any folder in a graphical session with
[Tk support](installation.md#confirmation). If the window cannot open,
Memory Point shows the command help. **Knowledge** lists records across
all projects in your connected stores. Personal store exclusions still
apply. Choose a store or project to narrow the list, then
enter a query and press Enter. **Filters** narrows results by type, status,
date and author. Choose **Apply** to filter or **Reset** to clear the search
and filters. The list groups matching titles by kind and shows their dates.
Open a title to edit the record. **After** shows your draft. Choose **Before**
to read the saved record, then return to **After** to keep editing or save.
Records you cannot edit open in the same card in read-only mode.
In a read-only card or in **Before**, open **More** → **Tags and links**
and select a linked title. **Back** or Esc returns to the previous card
with your draft intact.

Open **History** and expand a version to read its card. To see what was
known and effective at an earlier time, choose **At that time**, enter a
timestamp such as `2026-04-10T09:30:00+03:00` and choose **Show**.
**All history** returns to the versions grouped by day.

For example, find the rule about `cust_id` and edit the column name. Open
**Impact** before saving. Start with conflicts and direct links, then review
possible matches based on wording. A shared phrase is a lead to investigate.
You can copy a file location to check the reference in your code editor.

Check the destination and scope before choosing **Save**. If other records
need review, **Related records** groups them by reason. Open a title in a
separate window and choose **Apply** to include your edits or **Cancel** to
discard them. You can return to the draft without losing applied edits.
Leave any other rows untouched. Choose **Save changes** to save the group.
If further links need review, inspect the new rows and save again.
A replacement preserves the previous version. If the checkout or a record
changed elsewhere, copy your draft before reloading the catalog.

Open **Context** to see what an agent can receive from saved records.
Choose **Open folder…** under **Projects** to switch projects.
**Session start** shows the initial response. Select a path in the tree or
type a project-relative path and press Enter to see additional context.
Use the store selector and tabs to narrow the list. **get_context response**
and **Copy** always use the full response for that session start or path,
including stores hidden by the display filter.

## Capture the reason while you have it

Suppose an agent suggests renaming an awkward column. Your partner's importer
would stop recognizing it. Reply in the conversation where you spotted it.

> Keep the column named `cust_id`. Our shipping partner matches headers
> exactly. Save that rule in Memory Point for `exports/shipping/` only.

Replace the folder with one that exists in your project. The agent prepares
a record. With the default `auto` policy, review the text, scope and destination
in the confirmation dialog.
In the desktop window edit the title and text directly. Open **More** for
conditions, reasons, validity dates, links and notes. **Sources** shows cited
material when available. Expand a card to edit one part of a
group. In a group of corrections, switch between **Before** and **After**
to compare the complete records. Your edits stay in **After**.

For a new independent record, select where to save it under **Store**.
Under **Projects**, choose the current project's **Paths** option. Click the
folder icon to select `exports/shipping/` or type the path. Use **Add path**
for more folders. Open **Scope** for **Add exclusion**.
Alt+D focuses the store and Alt+S focuses the project. Alt+T switches
between light and dark without resetting the draft.

Review the cards and choose **Save** or **Save changes** to confirm the
proposal. Return all cards to **After** before saving a batch of corrections.
**Cancel** or Escape leaves the whole group unsaved. Ctrl+Enter activates
the main button. Alt+C focuses the title and Alt+B focuses the group list.

With [MCP forms](installation.md#confirmation), **Save** accepts a new record,
**Request changes** sends a correction to the agent for another review and
**Skip** leaves the proposal unsaved.
By default, the record is personal. To share it, name
the [team store](team-setup.md) in the request.

Here is an earlier example of a confirmation and the same rule in another
session. In this example the client renders the MCP form. Current record IDs start with
the store name, such as `default~`.

![A user approves storing amounts as integer cents. A fresh session retrieves the same rule with its original ID.](images/first-rule.png)

## Choose the scope

The **store** determines where a record lives. The **scope** determines
where it applies. A personal rule can apply to just one project.

| Tell the agent | Scope | When to use it |
| --- | --- | --- |
| “Only in this project” | `.` | A project-specific definition of a sale |
| “Across projects using this store” | `./` | A standard used by every connected service in a family |
| “Inside the shipping exporter” | `exports/shipping/` | One partner's column names |
| “Only in this file” | `exports/shipping/orders.py` | A custom conversion for a single feed |
| “For these files” | `docs/**/tutorial-*.md` | Worked examples in tutorials |

A deeper scope overrides a broader one. Ask for an exclusion if a rule
should skip a path. A rule with exclusions is checked against file paths.
To compare startup and file-specific context, run these commands from the
project root, using a real path for the second command.

```sh
memorypoint get_context
memorypoint get_context exports/shipping/orders.py
```

The second command shows records specific to the file and its parent folders.
A folder request alone covers that folder. Use the full file path to see
file-specific rules.

## Find or revise a decision

| Situation | Ask in chat |
| --- | --- |
| You've forgotten the reason | “Find the decision about shipping headers. Show the reason, author and earlier versions.” |
| A rule may be stale | “Compare the shipping rules with the current partner specification. Flag disagreements for me to resolve.” |
| The partner has migrated | “The partner now requires `customer_id`. Replace the old rule for this exporter and show me the change.” |
| The integration has closed | “Retire the shipping partner's header rule. Show me which record you're changing.” |

Review the proposed change before confirming. Replacements preserve the
previous version. Retired records stay in history and leave active context.
You can also ask the agent to retire the refund rule in the example folder
after the quick start.

## Find the source

Use the archive to check what a document actually says. For example, copy a
specification into an embedded store's `.memorypoint/archive/` folder or
connect an existing local folder. This example assumes a project store
named `orders` and an existing folder called `Team Vault`.

```sh
memorypoint store list
memorypoint archive connect "$HOME/Notes/Team Vault" --store orders --name team
```

> Find the passage in the shipping specification that lists required
> headers. Quote it with its location. Did we confirm the change or
> only discuss it?

Search runs locally with the bundled multilingual model. The MCP server
indexes files while running and catches up on restart. If coverage is
incomplete, check again after indexing before drawing conclusions.
An archive passage is evidence. Your [confirmation policy](installation.md#confirmation)
applies to changes based on that evidence.

To read further, ask for the whole document or the section around the passage.
To review all new and changed files, tell your local agent “Extract new
archive knowledge for the orders store.” It [claims a list of files](REFERENCE.md#archive-extraction)
and reads them with its own tools. Check each proposal against its sources.
Use **Request changes** to correct it or **Skip** to leave it unsaved.
For a question about a single note, just ask the agent to read that note.

The connection is local to this computer. Each teammate connects their
own copy. To detach the folder while keeping the originals, run
`memorypoint archive disconnect team --store orders`.

[Supported formats and indexing](REFERENCE.md#archive) · [Privacy and sharing](privacy.md)
