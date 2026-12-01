"""Localized practice guidance for public fallback lessons, not official exams."""
WORDS={
 "ru":(
   "Помоги мне понять тему «{title}». Объясни понятия простым языком, покажи небольшой пример и задай вопрос на понимание. Не выполняй задание вместо меня.",
   "Проведи меня через практическое задание: {task}. Разбей работу на этапы, предложи проверяемые критерии результата и дождись моей попытки.",
   "Проверь моё решение задания «{title}» по моему описанию и доказательствам. Укажи ошибки, ограничения, вопросы лицензий и приватности, затем предложи одну правку. Не утверждай, что видел файлы, которых я не предоставил."),
 "uk":(
   "Допоможи мені зрозуміти тему «{title}». Поясни поняття просто, покажи невеликий приклад і постав питання на розуміння. Не виконуй завдання замість мене.",
   "Проведи мене через практичне завдання: {task}. Поділи роботу на етапи, запропонуй перевірні критерії результату й дочекайся моєї спроби.",
   "Перевір моє рішення завдання «{title}» за моїм описом і доказами. Вкажи помилки, обмеження, питання ліцензій та приватності, запропонуй одну правку. Не стверджуй, що бачив ненадані файли."),
 "pl":(
   "Pomóż mi zrozumieć temat „{title}”. Wyjaśnij pojęcia prostym językiem, pokaż mały przykład i zadaj pytanie sprawdzające. Nie wykonuj zadania za mnie.",
   "Poprowadź mnie przez ćwiczenie: {task}. Podziel pracę na etapy, zaproponuj sprawdzalne kryteria wyniku i poczekaj na moją próbę.",
   "Oceń moje rozwiązanie zadania „{title}” na podstawie mojego opisu i dowodów. Wskaż błędy, ograniczenia, kwestie licencji i prywatności, zaproponuj jedną poprawkę. Nie twierdź, że widziałeś nieudostępnione pliki.")
}
def localize_fallback_prompts(lesson,lang):
    """Preserve English and already localized content; generate guidance from actual assignment."""
    if lang not in WORDS or lesson.get("content_language")!=lang or lesson.get("prompts_language")==lang:
        return lesson
    title=lesson.get("title")
    task=lesson.get("assignment")
    if not isinstance(title,str) or not title.strip() or not isinstance(task,str) or not task.strip():
        return lesson
    prompts=[template.format(title=title.strip()[:200],task=task.strip()[:1000]) for template in WORDS[lang]]
    return {**lesson,"prompts":prompts,"prompts_language":lang,"prompts_origin":"localized_assignment_guidance"}
