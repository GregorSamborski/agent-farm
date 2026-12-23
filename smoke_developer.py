from developer import Project, bundle, check

if __name__ == "__main__":

    def test(js):
        return check(
            bundle(Project(body="<main>Ready</main>", css="main{color:green}", js=js))
        )

    a = test("document.querySelector('main').textContent='OK'")
    assert a["image"] and not a["issues"], a["issues"]
    b = test("throw new Error('test failure')")
    assert any("test failure" in x for x in b["issues"]), b["issues"]
    print("Developer preview and JS error detection passed")
    broken=test("let x=1;}")
    assert broken.get("syntax") and "app.js:1:" in broken["issues"][0], broken["issues"]
    print("JavaScript syntax gate passed")
