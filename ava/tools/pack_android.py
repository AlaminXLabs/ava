"""15 Android app helpers. They only write text for you to use."""
import re
from xml.sax.saxutils import escape, quoteattr

from ..packbase import items, num, pack, text, whole


def ident(a, key="name"):
    value = text(a, key)
    if not re.fullmatch(r"[A-Za-z_]\w*", value):
        raise ValueError("'%s' must be one plain word" % key)
    return value


def sizes(a):
    dp = num(a, "dp")
    return {k: round(dp * f) for k, f in (("mdpi", 1), ("hdpi", 1.5), ("xhdpi", 2), ("xxhdpi", 3), ("xxxhdpi", 4))}


TOOLS = {
    "string_xml": (lambda a: "<string name=\"%s\">%s</string>" % (
        ident(a), escape(text(a)).replace("'", "\\'")), "name, text", {"name": "title", "text": "Hi"}),
    "color_xml": (lambda a: "<color name=\"%s\">%s</color>" % (ident(a), escape(text(a, "hex"))), "name, hex",
                  {"name": "main", "hex": "#336699"}),
    "dimen_sizes": (sizes, "dp", {"dp": 48}),
    "permission_line": (lambda a: "<uses-permission android:name=\"android.permission.%s\" />" % ident(a).upper(),
                        "name", {"name": "internet"}),
    "activity_line": (lambda a: "<activity android:name=\".%s\" android:exported=\"false\" />" % ident(a), "name",
                      {"name": "MainActivity"}),
    "button_xml": (lambda a: "<Button\n    android:id=\"@+id/%s\"\n    android:layout_width=\"match_parent\"\n"
                   "    android:layout_height=\"wrap_content\"\n    android:text=%s />" % (ident(a), quoteattr(text(a))),
                   "name, text", {"name": "ok", "text": "OK"}),
    "edittext_xml": (lambda a: "<EditText\n    android:id=\"@+id/%s\"\n    android:layout_width=\"match_parent\"\n"
                     "    android:layout_height=\"wrap_content\"\n    android:hint=%s />" % (
                         ident(a), quoteattr(text(a))), "name, text", {"name": "input", "text": "Name"}),
    "toast_java": (lambda a: "Toast.makeText(this, \"%s\", Toast.LENGTH_SHORT).show();" % text(a).replace("\\", "\\\\")
                   .replace('"', '\\"'), "text", {"text": "Saved"}),
    "intent_java": (lambda a: "startActivity(new Intent(this, %s.class));" % ident(a), "name", {"name": "SecondActivity"}),
    "prefs_java": (lambda a: "SharedPreferences p = getSharedPreferences(\"app\", MODE_PRIVATE);\n"
                   "p.edit().putString(\"%s\", value).apply();\nString %s = p.getString(\"%s\", \"\");" % (
                       (ident(a),) * 3), "name", {"name": "user"}),
    "model_class": (lambda a: "public class %s {\n%s\n}" % (ident(a), "\n".join(
        "    public String %s;" % ident({"name": f}) for f in items(a, "fields"))), "name, fields",
        {"name": "User", "fields": ["id", "title"]}),
    "version_code": (lambda a: (lambda p: p[0] * 10000 + p[1] * 100 + p[2])(
        ([int(x) for x in text(a, "version").split(".")] + [0, 0])[:3]), "version like 1.4.2", {"version": "1.4.2"}),
    "activity_name_check": (lambda a: "ok" if re.fullmatch(r"[A-Z][A-Za-z0-9]*Activity", text(a, "name"))
                            else "use a name like MainActivity", "name", {"name": "MainActivity"}),
    "res_file_name": (lambda a: re.sub(r"[^a-z0-9_]+", "_", text(a).lower()).strip("_"), "text",
                      {"text": "My Icon-1.png"}),
    "icon_sizes": (lambda a: {k: whole(a, "base", 1, 1024, 48) * f // 2 for k, f in
                              (("mdpi", 2), ("hdpi", 3), ("xhdpi", 4), ("xxhdpi", 6), ("xxxhdpi", 8))}, "base",
                   {"base": 48}),
}

pack(globals(), "pack_android", "Android app helpers",
     "android|xml|java|apk|button|layout|অ্যাপ|এন্ড্রয়েড|বাটন", TOOLS)
