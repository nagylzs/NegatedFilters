<?php

namespace Kanboard\Plugin\NegatedFilters\Filter;

use Kanboard\Core\Filter\FilterInterface;
use Kanboard\Filter\BaseFilter;
use Kanboard\Model\TaskModel;

/**
 * The negation of a search filter: not_<attribute>:<value> finds exactly the tasks
 * that <attribute>:<value> does not find.
 *
 * The tasks found by the positive filter are selected by a subquery on the same task query
 * the search runs on (TaskFinderModel::getExtendedQuery), and the condition is
 * tasks.id NOT IN (subquery). So every value form of the positive filter works the same way
 * (ids, me, nobody, anybody, none, partial names), and the two results are complements.
 *
 * Several values of one attribute (not_column:A not_column:B) mean "neither A nor B".
 * Kanboard's LexerBuilder applies a repeated attribute as an OR of the values, with one clone
 * of the filter per value; for a negation that would mean "not A or not B", which matches
 * every task. The clones therefore share their values: PHP clones objects shallowly, so
 * $batch is the same object in the original filter and in all its clones. The first clone
 * that is applied adds tasks.id NOT IN (tasks with A or tasks with B), the others add nothing.
 * LexerBuilder sets the values of all clones before it applies any of them
 * (LexerBuilder::applyFilters, OrCriteria::apply); test/check.py checks this.
 *
 * Each value gets its own subquery, joined by tasks.id IN (...) OR tasks.id IN (...): a
 * positive filter may add several conditions meant to be AND-ed (Group_assign's
 * allassignees:nobody adds three), and in a common OR group they would be OR-ed.
 */
class NegatedFilter extends BaseFilter implements FilterInterface
{
    /**
     * Search attribute, e.g. not_column
     *
     * @var string
     */
    private $attribute;

    /**
     * The core filter that is negated (prototype, cloned for each value)
     *
     * @var FilterInterface
     */
    private $positiveFilter;

    /**
     * Returns a new task query for the subquery (the same query the search runs on)
     *
     * @var callable
     */
    private $baseQueryFactory;

    /**
     * Values of one search, shared by the clones: {values: string[], applied: bool}
     *
     * @var \stdClass
     */
    private $batch;

    /**
     * The signature is fixed by FilterInterface; the rest is set with the setters below.
     */
    public function __construct($value = null)
    {
        parent::__construct($value);
        $this->batch = (object) array('values' => array(), 'applied' => false);
    }

    /**
     * @param  string $attribute  e.g. not_column
     * @return $this
     */
    public function setAttribute($attribute)
    {
        $this->attribute = $attribute;
        return $this;
    }

    /**
     * @param  FilterInterface $positiveFilter  the core filter to negate, set up as in FilterProvider
     * @return $this
     */
    public function setPositiveFilter(FilterInterface $positiveFilter)
    {
        $this->positiveFilter = $positiveFilter;
        return $this;
    }

    /**
     * @param  callable $baseQueryFactory  returns a new task query for the subquery
     * @return $this
     */
    public function setBaseQueryFactory(callable $baseQueryFactory)
    {
        $this->baseQueryFactory = $baseQueryFactory;
        return $this;
    }

    public function getAttributes()
    {
        return array($this->attribute);
    }

    /**
     * After the condition has been added, the next value starts a new search,
     * should the same lexer be used for a second search.
     */
    public function withValue($value)
    {
        if ($this->batch->applied) {
            $this->batch->values = array();
            $this->batch->applied = false;
        }

        $this->batch->values[] = $value;
        $this->value = $value;

        return $this;
    }

    public function apply()
    {
        if ($this->batch->applied) {
            return $this;
        }

        $this->batch->applied = true;

        $subqueries = array();

        foreach (array_unique($this->batch->values) as $value) {
            $subquery = $this->newTaskIdQuery();
            $filter = clone $this->positiveFilter;
            $filter->withValue($value)->withQuery($subquery)->apply();
            $subqueries[] = $subquery;
        }

        if (count($subqueries) === 1) {
            $matching = $subqueries[0];
        } else {
            $matching = $this->newTaskIdQuery()->beginOr();

            foreach ($subqueries as $subquery) {
                $matching->inSubquery(TaskModel::TABLE.'.id', $subquery);
            }

            $matching->closeOr();
        }

        $this->query->notInSubquery(TaskModel::TABLE.'.id', $matching);

        return $this;
    }

    /**
     * @return \PicoDb\Table  the ids of the tasks of the search's own task query
     */
    private function newTaskIdQuery()
    {
        return call_user_func($this->baseQueryFactory)->columns(TaskModel::TABLE.'.id');
    }
}
