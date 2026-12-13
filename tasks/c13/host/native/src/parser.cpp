#include "arena.hpp"
#include <algorithm>
#include <array>
#include <iterator>
#include <unordered_set>

namespace warehouse {
namespace {
class Parser {
    std::string_view sql_;
    Dialect dialect_;
    std::vector<Token> tokens_;
    size_t pos_=0;
    int recursion_=0;
    Arena& a_;
    struct Depth {
        int& n;
        Depth(int& n,Id pos):n(n) { if (++n>280) throw SyntaxError("Query nesting limit",pos); }
        ~Depth(){--n;}
    };
    std::string_view text(size_t ahead=0) const {
        if (pos_+ahead>=tokens_.size()) return {};
        auto t=tokens_[pos_+ahead];
        return sql_.substr(t.start,t.length);
    }
    bool is(std::string_view key,size_t ahead=0) const {
        auto word=text(ahead);
        if (word.size()!=key.size()) return false;
        for (size_t i=0;i<word.size();++i) {
            char c=word[i];
            if (c>='a' && c<='z') c=char(c-'a'+'A');
            if (c!=key[i]) return false;
        }
        return true;
    }
    bool take(std::string_view key) { if (!is(key)) return false; ++pos_; return true; }
    Id at() const { return pos_<tokens_.size()?tokens_[pos_].start:(tokens_.empty()?0:tokens_.back().start); }
    [[noreturn]] void fail(const char* error) const { throw SyntaxError(error,at()); }
    void need(std::string_view key) { if (!take(key)) fail("Expected SQL token"); }
    bool identifier() const {
        return pos_<tokens_.size() && (tokens_[pos_].kind==Kind::word || tokens_[pos_].kind==Kind::quoted);
    }
    Id ident() {
        if (!identifier()) fail("Expected identifier");
        bool quoted=tokens_[pos_].kind==Kind::quoted;
        auto word=text(); ++pos_;
        return a_.ident(quoted?unquote(word):std::string(word),quoted);
    }
    bool alias_next() const {
        static const std::unordered_set<std::string> reserved={
            "FROM","WHERE","HAVING","QUALIFY","JOIN","INNER","LEFT","RIGHT","FULL","CROSS","ON","USING",
            "GROUP","ORDER","FETCH","LIMIT","OFFSET","WINDOW","UNION","EXCEPT","INTERSECT","DESC","ASC",
            "WHEN","THEN","ELSE","END","NULLS","ROWS","RANGE","AS","AND","OR","LATERAL","OUTER","PIVOT","SEMI","ANTI","ESCAPE","COLLATE","SEPARATOR","WITHIN","WITH","UNPIVOT","FOR","EXCLUDE","INCLUDE","SIMILAR","AGAINST","ORDINALITY","DEFAULT"};
        return identifier() && !reserved.contains(upper(text()));
    }
    template<class F> Id sequence(F f) {
        std::vector<Id> values{f()};
        while (take(",")) values.push_back(f());
        return a_.list(values);
    }
    Id data_type() {
        if (!identifier()) fail("Expected data type");
        std::string kind=upper(text()); ++pos_;
        if(kind=="NULLABLE"&&dialect_.name=="clickhouse"){need("(");Id ty=data_type();need(")");return ty;}
        if(kind=="DATETIME2")kind="TIMESTAMP";
        if(kind=="VARCHAR2")kind="VARCHAR";
        if(kind=="INT8"&&dialect_.name=="clickhouse")kind="TINYINT";
        if(kind=="INT16")kind="SMALLINT";
        if(kind=="TUPLE"&&dialect_.name=="clickhouse")kind="STRUCT";
        if(kind=="NUMBER"&&dialect_.name=="oracle")kind="DECIMAL";
        if (kind=="DOUBLE") take("PRECISION");
        if (kind=="INTEGER" || kind=="INT32") kind="INT";
        if (kind=="INT64") kind="BIGINT";
        if (kind=="FLOAT64") kind="DOUBLE";
        if (kind=="STRING") kind="TEXT";
        Id args=missing;
        bool nested=kind=="STRUCT"||kind=="ARRAY"||kind=="MAP"||kind=="LIST";
        bool angle=nested && take("<");
        if (angle || take("(")) {
            args=sequence([&]{
                if(kind=="STRUCT"){
                    Id key=ident();take(":");
                    return a_.node("ColumnDef",{{"this",key},{"kind",data_type()}});
                }
                if(nested)return data_type();
                Id val=expression();
                if(dialect_.name=="oracle"&&(is("BYTE")||is("CHAR")))++pos_;
                return a_.node("DataTypeParam",{{"this",val}});
            });
            need(angle?">":")");
        }
        if(kind=="INTERVAL"&&identifier()&&!is("AS")){
            Id unit=ident(),end=missing;
            if(take("TO"))end=ident();
            args=a_.node("IntervalSpan",{{"this",unit},{"expression",end}});
        }
        if(kind=="TIMESTAMP"&&take("WITH")){need("TIME");need("ZONE");kind="TIMESTAMPTZ";}
        Id charset=missing;
        if(take("CHARACTER")){need("SET");charset=ident();}
        Id result=a_.node("DataType",{{"this",a_.scalar("#enum","DataType.Type."+kind)},{"expressions",args},{"charset",charset}});
        while(is("LIST")||is("[")){
            bool list=take("LIST");
            if(!list){need("[");need("]");}
            result=a_.node("DataType",{{"this",a_.scalar("#enum",list?"DataType.Type.LIST":"DataType.Type.ARRAY")},{"expressions",a_.list({result})}});
        }
        return result;
    }
    Id alias(Id x) {
        if (take("AS") || alias_next())
            return a_.node("Alias",{{"this",x},{"alias",ident()}});
        return x;
    }
    Id table_pivot(Id input){
        bool reverse=take("UNPIVOT");if(!reverse)need("PIVOT");
        Id nulls=missing;
        if(is("INCLUDE")||is("EXCLUDE")){
            nulls=a_.scalar("#str",upper(text()));++pos_;need("NULLS");
        }
        need("(");
        Id aggs=sequence([&]{return alias(expression());});
        need("FOR");Id key=expression(4);need("IN");need("(");
        Id axis=sequence([&]{return alias(expression());});need(")");
        Id default_value=missing;
        if(take("DEFAULT")){need("ON");need("NULL");need("(");default_value=expression();need(")");}
        need(")");
        Id tag=missing;if(take("AS")||alias_next())tag=ident();
        return a_.node("PivotRelation",{{"this",input},{"expressions",aggs},{"field",key},{"axis",axis},
            {"default",default_value},{"alias",tag},{"nulls",nulls},{"reverse",a_.scalar("#bool",reverse?"true":"false")}});
    }
    Id relation() {
        bool lateral=take("LATERAL");
        Id x;
        bool paren_values=is("(")&&is("VALUES",1);
        if(paren_values)need("(");
        if(take("VALUES")){
            Id rows=sequence([&]{
                need("(");Id row=sequence([&]{return expression();});need(")");
                return a_.node("Tuple",{{"expressions",row}});
            });
            if(paren_values)need(")");
            x=a_.node("Values",{{"expressions",rows}});
        }else if (take("(")) { x=a_.node("Subquery",{{"this",query()}}); need(")"); }
        else {
            Id name=ident(),schema=missing,catalog=missing;
            while (take(".")) { catalog=schema;schema=name;name=ident(); }
            if(take("(")){
                auto label=upper(a_.name(name));
                Id func=function(label);
                x=a_.node("TableFunction",{{"this",func},{"db",schema},{"catalog",catalog}});
            }else x=a_.node("Table",{{"this",name},{"db",schema},{"catalog",catalog}});
        }
        if(is("WITH")&&is("ORDINALITY",1)){
            pos_+=2;x=a_.node("Ordinality",{{"this",x}});
        }
        if (lateral) x=a_.node("Lateral",{{"this",x}});
        if (take("AS") || alias_next()) {
            Id name=ident(),columns=missing;
            if (take("(")) { columns=sequence([&]{return ident();});need(")"); }
            Id tag=a_.node("TableAlias",{{"this",name},{"columns",columns}});
            auto n=a_.nodes[x];
            std::vector<Child> args;
            for (Id i=0;i<n.count;++i) {
                auto e=a_.edges[n.edge+i];
                args.emplace_back(a_.str(e.role),e.child);
            }
            // Names must remain valid through the allocation of the new parent.
            std::string type(a_.kind(x));
            args.emplace_back("alias",tag);
            x=a_.make(type,"",args);
        }
        while(is("PIVOT")||is("UNPIVOT"))x=table_pivot(x);
        return x;
    }
    Id order() {
        return a_.node("Order",{{"expressions",sequence([&]{
            Id x=expression();
            bool desc=take("DESC");
            if (!desc) take("ASC");
            bool first=false;
            if (take("NULLS")) { first=take("FIRST"); if (!first) need("LAST"); }
            else {
                bool last=dialect_.name=="duckdb"||dialect_.name=="trino"||dialect_.name=="presto"||dialect_.name=="clickhouse"||dialect_.name=="ledger"||dialect_.name=="quarry";
                bool large=dialect_.name=="postgres"||dialect_.name=="snowflake"||dialect_.name=="oracle"||dialect_.name=="redshift"||dialect_.name=="harbor";
                first=!last && (large?desc:!desc);
            }
            return a_.node("Ordered",{{"this",x},{"desc",a_.scalar("#bool",desc?"true":"false")},
                                      {"nulls_first",a_.scalar("#bool",first?"true":"false")}});
        })}});
    }
    Id window(Id x,bool definition=false) {
        Id label=missing,part=missing,ord=missing,spec=missing;
        if (take("(")) {
            if (identifier() && !is("PARTITION") && !is("ORDER") && !is("ROWS") && !is("RANGE"))
                label=ident();
            if (take("PARTITION")) {need("BY");part=sequence([&]{return expression();});}
            if (take("ORDER")) {need("BY");ord=order();}
            if (is("ROWS")||is("RANGE")||is("GROUPS")) {
                size_t begin=pos_;
                while (!text().empty() && !is(")")) ++pos_;
                if (begin<pos_) {
                    auto first=tokens_[begin], last=tokens_[pos_-1];
                    spec=a_.node("FrameTokens",{{"this",a_.scalar("#str",sql_.substr(first.start,last.start+last.length-first.start))}});
                }
            }
            need(")");
        } else label=ident();
        return a_.node("Window",{{"this",x},{"alias",label},{"partition_by",part},{"order",ord},{"spec",spec},
                                 {"over",definition?missing:a_.scalar("#str","OVER")}});
    }
    Id function(std::string name) {
        if((name=="CONVERT"||name=="TRY_CONVERT")&&dialect_.name=="tsql"){
            Id ty=data_type();need(",");Id val=expression();
            Id style=take(",")?expression():missing;need(")");
            return a_.node(name=="CONVERT"?"Cast":"TryCast",{{"this",val},{"to",ty},{"style",style}});
        }
        if(name=="TRIM"||name=="LTRIM"||name=="RTRIM"){
            std::string side=name=="LTRIM"?"LEADING":name=="RTRIM"?"TRAILING":"";
            if(is("LEADING")||is("TRAILING")||is("BOTH")){side=upper(text());++pos_;}
            Id first=is("FROM")?missing:expression(),chars=missing;
            if(take("FROM")){chars=first;first=expression();}
            else if(take(","))chars=expression();
            need(")");
            return a_.node("Trim",{{"this",first},{"expression",chars},{"position",side.empty()?missing:a_.scalar("#str",side)}});
        }
        if (name=="CAST"||name=="TRY_CAST"||name=="SAFE_CAST") {
            Id x=expression();need("AS");Id ty=data_type();need(")");
            return a_.node(name=="CAST"?"Cast":"TryCast",{{"this",x},{"to",ty}});
        }
        if (name=="EXISTS") {
            Id sub=query();need(")");return a_.node("Exists",{{"this",sub}});
        }
        if(name=="GROUP_CONCAT"||name=="LISTAGG"||name=="STRING_AGG"){
            bool unique=take("DISTINCT");
            Id val=expression(),sep=missing,sort=missing,overflow=missing;
            if(unique)val=a_.node("Distinct",{{"expressions",a_.list({val})}});
            if(take("ORDER")){need("BY");sort=order();}
            if(take("SEPARATOR")||take(","))sep=expression();
            if(take("ON")){
                need("OVERFLOW");
                size_t first=pos_;
                while(pos_<tokens_.size()&&!is(")"))++pos_;
                if(pos_>first){
                    auto begin=tokens_[first],end=tokens_[pos_-1];
                    overflow=a_.scalar("#str",sql_.substr(begin.start,end.start+end.length-begin.start));
                }
            }
            need(")");
            if(take("WITHIN")){need("GROUP");need("(");need("ORDER");need("BY");sort=order();need(")");}
            return a_.node("GroupConcat",{{"this",val},{"separator",sep},{"order",sort},{"overflow",overflow}});
        }
        bool distinct=take("DISTINCT");
        std::vector<Id> args;
        if (!take(")")) {
            do {
                Id item=expression();
                if (take("AS")) item=a_.node("PropertyEQ",{{"this",ident()},{"expression",item}});
                args.push_back(item);
            } while(take(","));
            need(")");
        }
        if(name=="COUNTD"&&dialect_.name=="tableau"){distinct=true;name="COUNT";}
        if(name=="COUNT_BIG"&&dialect_.name=="tsql")name="COUNT";
        if(name=="TIMESTAMP_TRUNC"||name=="DATE_TRUNC"||((dialect_.name=="hive"||dialect_.name=="spark")&&name=="TRUNC")){
            if(args.size()!=2)fail("Date truncation expects a unit and value");
            bool reversed=name=="TIMESTAMP_TRUNC"||name=="TRUNC"||dialect_.name=="bigquery";
            return a_.node("DateTrunc",{{"this",args[reversed?0:1]},{"unit",args[reversed?1:0]}});
        }
        if(name=="DATE_DIFF"||name=="DATEDIFF"||name=="TIMESTAMP_DIFF"||name=="TIMESTAMPDIFF"){
            if(args.size()<2||args.size()>3)fail("Date difference arity");
            Id start=args[1],end=args[0],unit=a_.ident("DAY");
            if(args.size()==3){
                bool unit_first=dialect_.name=="trino"||dialect_.name=="presto"||dialect_.name=="duckdb"||
                    dialect_.name=="tsql"||dialect_.name=="databricks"||dialect_.name=="mysql"||
                    dialect_.name=="snowflake"||dialect_.name=="starrocks"||dialect_.name=="spark";
                if(unit_first){
                    unit=args[0];start=args[1];end=args[2];
                    if(dialect_.name=="starrocks"){std::swap(start,end);}
                }else unit=args[2];
            }
            return a_.node(name.starts_with("TIMESTAMP")?"TimestampDiff":"DateDiff",
                           {{"this",end},{"expression",start},{"unit",unit}});
        }
        if(name=="ARRAY")return a_.node("Array",{{"expressions",a_.list(args)}});
        if (distinct) args={a_.node("Distinct",{{"expressions",a_.list(args)}})};
        static const std::unordered_map<std::string,std::string> funcs={
            {"SAFE_DIVIDE","SafeDivide"},{"NET_RATIO","SafeDivide"},{"SUM","Sum"},{"AVG","Avg"},
            {"MIN","Min"},{"MAX","Max"},{"COUNT","Count"},{"ABS","Abs"},{"UPPER","Upper"},{"LOWER","Lower"},
            {"COALESCE","Coalesce"},{"IFNULL","Coalesce"},{"NVL","Coalesce"},{"NULLIF","Nullif"},
            {"SUBSTR","Substring"},{"SUBSTRING","Substring"},{"ROW_NUMBER","RowNumber"},
            {"DENSE_RANK","DenseRank"},{"RANK","Rank"},{"GREATEST","Greatest"},{"UPPER_ENVELOPE","Greatest"},
            {"STRUCT","Struct"},{"STRUCT_PACK","Struct"},{"LAST_DAY","LastDay"},{"BOOK_CLOSE","LastDay"},
            {"ARRAY_LENGTH","ArraySize"},{"SIZE","ArraySize"},{"CHANNEL_COUNT","ArraySize"},
            {"EVENT_INSTANT","UnixToTime"},{"TIMESTAMP_SECONDS","UnixToTime"},{"SAME_KEY","NullSafeEQ"},
            {"IF","If"},{"IFF","If"},{"IIF","If"},{"ROUND","Round"},{"DIV","IntDiv"},{"DATE_TRUNC","DateTrunc"},
            {"REGEXP","RegexpLike"},{"REGEXP_LIKE","RegexpLike"},{"REGEXP_MATCHES","RegexpLike"},
            {"INSTR","StrPosition"},{"STRPOS","StrPosition"},{"LOCATE","StrPosition"},
            {"DATE_FORMAT","TimeToStr"},{"STRFTIME","TimeToStr"},{"DATE_PARSE","StrToTime"},
            {"STRPTIME","StrToTime"},{"STR_TO_DATE","StrToDate"},{"PARSE_JSON","ParseJSON"},{"JSON","ParseJSON"},
            {"JSON_EXTRACT","JSONExtract"},{"JSON_EXTRACT_SCALAR","JSONExtractScalar"},{"GET_JSON_OBJECT","JSONExtract"},
            {"HASHBYTES","HashBytes"},{"REGEXP_SUBSTR","RegexpExtract"},{"REGEXP_EXTRACT","RegexpExtract"},
            {"EPOCH_MS","UnixMillis"},{"TIMESTAMP_MILLIS","UnixMillis"},{"TO_DATE","ToDate"},
            {"FROM_HEX","Unhex"},{"UNHEX","Unhex"},{"TO_HEX","LowerHex"},
            {"LENGTH","Length"},{"LEN","Length"},{"CHAR_LENGTH","Length"},{"LCASE","Lower"},{"UCASE","Upper"}};
        auto it=funcs.find(name);
        if (it==funcs.end()) return a_.node("Anonymous",{{"this",a_.scalar("#str",name)},{"expressions",a_.list(args)}});
        std::string k=it->second;
        Id x=args.empty()?missing:args[0], y=args.size()>1?args[1]:missing,z=args.size()>2?args[2]:missing;
        if((name=="STRFTIME"&&dialect_.name=="sqlite")||name=="LOCATE")std::swap(x,y);
        if(k=="TimeToStr"||k=="StrToTime"||k=="StrToDate")return a_.node(k,{{"this",x},{"format",y}});
        if(k=="RegexpExtract"){
            if(name=="REGEXP_EXTRACT"&&args.size()==2&&(dialect_.name=="hive"||dialect_.name=="spark"||dialect_.name=="spark2"))
                args.push_back(a_.literal("1"));
            return a_.node("RegexpExtract",{{"expressions",a_.list(args)}});
        }
        if (k=="Struct") return a_.node(k,{{"expressions",a_.list(args)}});
        if (k=="If") return a_.node(k,{{"this",x},{"true",y},{"false",z}});
        if (k=="Substring") return a_.node(k,{{"this",x},{"start",y},{"length",z}});
        if (k=="Coalesce"||k=="Greatest") {
            if (!args.empty()) args.erase(args.begin());
            return a_.node(k,{{"this",x},{"expressions",a_.list(args)}});
        }
        return a_.node(k,{{"this",x},{k=="Round"?"decimals":"expression",y}});
    }
    Id prefix() {
        if (pos_>=tokens_.size()) fail("Expected expression");
        if (take("(")) {
            bool sub=is("WITH")||is("SELECT");
            Id x=sub?query():expression();
            if(!sub&&take(",")){
                std::vector<Id> elements{x};
                do{elements.push_back(expression());}while(take(","));
                need(")");return a_.node("Tuple",{{"expressions",a_.list(elements)}});
            }
            need(")");
            return a_.node(sub?"Subquery":"Paren",{{"this",x}});
        }
        if(is("N")&&pos_+1<tokens_.size()&&tokens_[pos_+1].kind==Kind::text){
            ++pos_;auto val=unquote(text());++pos_;return a_.node("National",{{"this",a_.scalar("#str",val)}});
        }
        if((is("X")||is("B"))&&pos_+1<tokens_.size()&&tokens_[pos_+1].kind==Kind::text){
            auto type=take("X")?"HexString":"BitString";if(std::string_view(type)=="BitString")++pos_;
            auto digits=unquote(text());++pos_;
            return a_.node(type,{{"this",a_.scalar("#str",digits)}});
        }
        if (take("-")) return a_.node("Neg",{{"this",expression(7)}});
        if (take("NOT")) return a_.node("Not",{{"this",expression(3)}});
        if (take("*")) return a_.node("Star");
        if (take("NULL")) return a_.node("Null");
        if (is("TRUE")||is("FALSE")) {bool b=take("TRUE");if (!b) ++pos_;return a_.node("Boolean",{{"this",a_.scalar("#bool",b?"true":"false")}});}
        if(take("INTERVAL")){
            Id value=prefix();
            Id unit=missing;
            if(identifier()&&!is("AS")&&alias_next()){
                unit=a_.node("Var",{{"this",a_.scalar("#str",upper(text()))}});
                ++pos_;
            }
            return a_.node("Interval",{{"this",value},{"unit",unit}});
        }
        if(is("[")||((is("ARRAY")||is("LIST"))&&is("[",1))){
            std::string k=take("LIST")?"List":"Array";
            take("ARRAY");need("[");
            Id elements=is("]")?a_.list({}):sequence([&]{return expression();});
            need("]");return a_.node(k,{{"expressions",elements}});
        }
        if (take("CASE")) {
            Id base=is("WHEN")?missing:expression(),otherwise=missing;
            std::vector<Id> arms;
            while(take("WHEN")) {
                Id test=expression();need("THEN");Id value=expression();
                arms.push_back(a_.node("If",{{"this",test},{"true",value}}));
            }
            if(take("ELSE")) otherwise=expression();
            need("END");return a_.node("Case",{{"this",base},{"ifs",a_.list(arms)},{"default",otherwise}});
        }
        Kind k=tokens_[pos_].kind;
        if(k==Kind::number||k==Kind::text){
            auto t=text();++pos_;
            if(k==Kind::number)return a_.literal(t);
            auto literal=unquote(t);
            if(dialect_.backslash){
                std::string decoded;
                for(size_t i=0;i<literal.size();++i){
                    if(literal[i]=='\\'&&i+1<literal.size()){
                        char esc=literal[++i];
                        decoded+=esc=='n'?'\n':esc=='r'?'\r':esc=='t'?'\t':esc;
                    }else decoded+=literal[i];
                }
                literal=std::move(decoded);
            }
            return a_.literal(literal,true);
        }
        if (take("{")) {
            std::vector<Id> fields;
            if (!take("}")) {
                do {
                    auto tok=text();
                    if (tok.empty()) fail("Expected struct field");
                    ++pos_; need(":");
                    Id key=a_.ident(tok.front()=='\''?unquote(tok):std::string(tok));
                    fields.push_back(a_.node("PropertyEQ",{{"this",key},{"expression",expression()}}));
                } while(take(","));
                need("}");
            }
            return a_.node("Struct",{{"expressions",a_.list(fields)}});
        }
        if(!identifier()) fail("Expected expression");
        std::string label=upper(text());
        if(is("(",1)){++pos_;need("(");return function(label);}
        Id name=ident();
        if((label=="DATE"||label=="TIMESTAMP"||label=="TIMESTAMPTZ") && pos_<tokens_.size() && tokens_[pos_].kind==Kind::text) {
            Id field=prefix(),ty=a_.node("DataType",{{"this",a_.scalar("#enum","DataType.Type."+label)}});
            return a_.node("Cast",{{"this",field},{"to",ty}});
        }
        Id table=missing,db=missing;
        while(take(".")) {db=table;table=name;name=take("*")?a_.node("Star"):ident();}
        if(take("(")){
            Id f=function(upper(a_.name(name)));
            if(table!=missing)f=a_.node("Dot",{{"this",table},{"expression",f}});
            if(db!=missing)f=a_.node("Dot",{{"this",db},{"expression",f}});
            return f;
        }
        return a_.node("Column",{{"this",name},{"table",table},{"db",db}});
    }
    Id expression(int min_bp=0) {
        Depth depth(recursion_,at());
        Id x=prefix();
        while(pos_<tokens_.size()) {
            if(take("::")) {x=a_.node("Cast",{{"this",x},{"to",data_type()}});continue;}
            if(is(":")&&min_bp<=7){
                ++pos_;
                std::string path="$";
                do{
                    if(!identifier())fail("Expected JSON field");
                    path+="."+a_.name(ident());
                    while(take("[")){
                        if(is("]")||text().empty())fail("Expected JSON index");
                        path+="["+std::string(text())+"]";++pos_;need("]");
                    }
                }while(take("."));
                x=a_.node("JSONExtract",{{"this",x},{"expression",a_.literal(path,true)}});continue;
            }
            if(is("COLLATE")&&min_bp<=7){++pos_;x=a_.node("Collate",{{"this",x},{"expression",ident()}});continue;}
            if(is("SIMILAR")&&is("TO",1)&&min_bp<=3){pos_+=2;x=a_.node("SimilarTo",{{"this",x},{"expression",expression(4)}});continue;}
            if(is("ESCAPE")&&min_bp<=3){++pos_;x=a_.node("Escape",{{"this",x},{"expression",expression(4)}});continue;}
            if(take("OVER")) {x=window(x);continue;}
            if(take("[")){
                Id sub=sequence([&]{return expression();});
                need("]");x=a_.node("Bracket",{{"this",x},{"expressions",sub}});continue;
            }
            if(is("AT")&&is("TIME",1)&&is("ZONE",2)&&min_bp<=6){
                pos_+=3;x=a_.node("AtTimeZone",{{"this",x},{"zone",expression(7)}});continue;
            }
            if(is("IS")&&(is("DISTINCT",1)||(is("NOT",1)&&is("DISTINCT",2)))&&min_bp<=3){
                ++pos_;bool equal=take("NOT");need("DISTINCT");need("FROM");
                x=a_.node(equal?"NullSafeEQ":"NullSafeNEQ",{{"this",x},{"expression",expression(4)}});continue;
            }
            if(is("GROUPING")&&is("SETS",1))break;
            if (is("BETWEEN")&&min_bp<=3) {
                ++pos_;Id lo=expression(4);need("AND");Id hi=expression(4);
                x=a_.node("Between",{{"this",x},{"low",lo},{"high",hi}});continue;
            }
            if(is("IN")&&min_bp<=3) {
                ++pos_;need("(");
                bool sub=is("SELECT")||is("WITH");
                Id vals=sub?a_.node("Subquery",{{"this",query()}}):sequence([&]{return expression();});
                need(")");x=a_.node("In",{{"this",x},{sub?"query":"expressions",vals}});continue;
            }
            static const std::unordered_map<std::string,std::pair<int,const char*>> ops={
                {"OR",{1,"Or"}},{"AND",{2,"And"}},{"=",{3,"EQ"}},{"<>",{3,"NEQ"}},{"!=",{3,"NEQ"}},
                {"<",{3,"LT"}},{">",{3,"GT"}},{"<=",{3,"LTE"}},{">=",{3,"GTE"}},{"IS",{3,"Is"}},
                {"LIKE",{3,"Like"}},{"||",{4,"DPipe"}},{"+",{5,"Add"}},{"-",{5,"Sub"}},
                {"*",{6,"Mul"}},{"/",{6,"Div"}},{"//",{6,"IntDiv"}},{"%",{6,"Mod"}},{"^",{7,"Pow"}},{"~",{3,"RegexpLike"}},{"RLIKE",{3,"RegexpLike"}},
                {"=>",{1,"Kwarg"}},{"->",{1,"Arrow"}},{"ILIKE",{3,"ILike"}}};
            auto it=ops.find(upper(text()));
            if(it==ops.end()||it->second.first<min_bp) break;
            ++pos_;
            bool neg=it->first=="IS"&&take("NOT");
            Id rhs=expression(it->second.first+1);
            if(it->first=="->"&&(dialect_.name=="duckdb"||dialect_.name=="postgres"||dialect_.name=="sqlite")&&a_.kind(rhs)=="Literal"){
                auto path=a_.name(rhs);
                if(!path.starts_with("$"))path="$."+path;
                x=a_.node("JSONExtract",{{"this",x},{"expression",a_.literal(path,true)}});
            }else x=a_.node(it->second.second,{{"this",x},{"expression",rhs}});
            if(neg) x=a_.node("Not",{{"this",x}});
        }
        return x;
    }
    Id pipeline() {
        need("FROM");
        Id table=a_.node("Table",{{"this",ident()}});
        Id from=a_.node("From",{{"this",table}});
        Id predicate=missing,limit=missing,ordering=missing;
        std::vector<Id> projections{a_.node("Star")};
        while(pos_<tokens_.size()&&!is(";")){
            take("|");
            if(take("FILTER")){
                Id term=expression();
                predicate=predicate==missing?term:a_.node("And",{{"this",predicate},{"expression",term}});
            }else if(is("DERIVE")||is("SELECT")||is("AGGREGATE")){
                bool append=take("DERIVE");
                if(!append){++pos_;projections.clear();}
                bool list=take("{");
                do{
                    Id alias=missing;
                    if(identifier()&&is("=",1)){alias=ident();++pos_;}
                    Id value=expression();
                    if(alias!=missing)value=a_.node("Alias",{{"this",value},{"alias",alias}});
                    projections.push_back(value);
                }while(list&&take(","));
                if(list)need("}");
            }else if(take("TAKE")){
                limit=a_.node("Limit",{{"expression",expression()}});
            }else if(take("SORT")){
                bool list=take("{");
                std::vector<Id> terms;
                do{
                    bool desc=take("-");
                    take("+");
                    terms.push_back(a_.node("Ordered",{{"this",expression()},{"desc",a_.scalar("#bool",desc?"true":"false")},
                        {"nulls_first",a_.scalar("#bool",desc?"false":"true")}}));
                }while(list&&take(","));
                if(list)need("}");
                ordering=a_.node("Order",{{"expressions",a_.list(terms)}});
            }else fail("Unknown PRQL transformation");
        }
        return a_.node("Select",{{"expressions",a_.list(projections)},{"from",from},
                        {"where",predicate==missing?missing:a_.node("Where",{{"this",predicate}})},{"order",ordering},{"limit",limit}});
    }
    Id select() {
        need("SELECT");
        std::vector<Child> fields;
        if(take("DISTINCT")) fields.emplace_back("distinct",a_.node("Distinct"));
        Id top=missing;
        if(take("TOP")) top=expression(7);
        fields.emplace_back("expressions",sequence([&]{return alias(expression());}));
        if(take("FROM")) fields.emplace_back("from",a_.node("From",{{"this",relation()}}));
        std::vector<Id> joins;
        for(;;) {
            std::string side,kind;
            if(is("LEFT")||is("RIGHT")||is("FULL")){side=upper(text());++pos_;take("OUTER");}
            if(is("INNER")||is("CROSS")||is("ANTI")||is("SEMI")) {kind=upper(text());++pos_;}
            if(dialect_.name=="tsql"&&(is("LOOP")||is("HASH")||is("MERGE"))&&is("JOIN",1))++pos_;
            if(!take("JOIN")) {
                if(take(",")) kind="";
                else {if(!side.empty()||!kind.empty()) fail("Expected JOIN");break;}
            }
            Id rel=relation(),on=missing,using_cols=missing;
            if(take("ON")) on=expression();
            if(take("USING")) {need("(");using_cols=sequence([&]{return ident();});need(")");}
            joins.push_back(a_.node("Join",{{"this",rel},{"on",on},{"using",using_cols},
                {"side",side.empty()?missing:a_.scalar("#str",side)},{"kind",kind.empty()?missing:a_.scalar("#str",kind)}}));
        }
        if(!joins.empty()) fields.emplace_back("joins",a_.list(joins));
        if(take("WHERE")) fields.emplace_back("where",a_.node("Where",{{"this",expression()}}));
        if(take("GROUP")){
            need("BY");Id terms=sequence([&]{return expression();}),mode=missing;
            if(is("WITH")&&(is("ROLLUP",1)||is("CUBE",1))){++pos_;mode=a_.scalar("#str",upper(text()));++pos_;}
            fields.emplace_back("group",a_.node("Group",{{"expressions",terms},{"mode",mode}}));
        }
        if(take("HAVING")) fields.emplace_back("having",a_.node("Having",{{"this",expression()}}));
        if(take("QUALIFY")) fields.emplace_back("qualify",a_.node("Qualify",{{"this",expression()}}));
        if(take("WINDOW")) fields.emplace_back("windows",sequence([&]{Id k=ident();need("AS");return window(k,true);}));
        if(take("ORDER")){need("BY");fields.emplace_back("order",order());}
        if(take("LIMIT")) top=expression();
        if(top!=missing) fields.emplace_back("limit",a_.node("Limit",{{"expression",top}}));
        if(take("OFFSET")){
            fields.emplace_back("offset",a_.node("Offset",{{"expression",expression()}}));
            if(!take("ROWS"))take("ROW");
        }
        if(take("FETCH")){
            if(!take("FIRST"))need("NEXT");
            Id n=expression();
            if(!take("ROWS"))need("ROW");
            need("ONLY");
            fields.emplace_back("limit",a_.node("Limit",{{"expression",n}}));
        }
        return a_.make("Select","",fields);
    }
    Id query() {
        Depth guard(recursion_,at());
        Id ctes=missing;
        if(take("WITH")) {
            bool recursive=take("RECURSIVE");
            Id list=sequence([&]{
                Id name=ident(),cols=missing;
                if(take("(")){cols=sequence([&]{return ident();});need(")");}
                need("AS");Id mode=missing;
                if(take("NOT")){need("MATERIALIZED");mode=a_.scalar("#bool","false");}
                else if(take("MATERIALIZED"))mode=a_.scalar("#bool","true");
                need("(");Id q=query();need(")");
                return a_.node("CTE",{{"this",q},{"alias",a_.node("TableAlias",{{"this",name},{"columns",cols}})},{"materialized",mode}});
            });
            ctes=a_.node("With",{{"expressions",list},{"recursive",a_.scalar("#bool",recursive?"true":"false")}});
        }
        Id x=select();
        while(is("UNION")||is("INTERSECT")||is("EXCEPT")){
            std::string kind=take("UNION")?"Union":take("INTERSECT")?"Intersect":"Except";
            if(kind=="Except") ++pos_;
            bool all=take("ALL");if(!all) take("DISTINCT");
            Id right=select();
            x=a_.node(kind,{{"this",x},{"expression",right},{"distinct",a_.scalar("#bool",all?"false":"true")}});
        }
        if(ctes!=missing) {
            Node n=a_.nodes[x];
            std::vector<Child> args;
            for(Id i=0;i<n.count;++i){auto e=a_.edges[n.edge+i];args.emplace_back(a_.str(e.role),e.child);}
            args.emplace_back("with",ctes);
            std::string kind(a_.kind(x));
            x=a_.make(kind,"",args);
        }
        return x;
    }
public:
    Parser(std::string_view sql,Dialect d,Arena& arena,std::vector<Token> tokens):sql_(sql),dialect_(std::move(d)),tokens_(std::move(tokens)),a_(arena){
        const size_t expected=std::min<size_t>(tokens_.size()*2+8,1<<18);
        a_.nodes.reserve(expected);
        a_.parents.reserve(expected);
        a_.edges.reserve(expected);
        tokens_.erase(std::remove_if(tokens_.begin(),tokens_.end(),[](auto t){return t.kind==Kind::comment;}),tokens_.end());
    }
    Id parse_one() {
        Id root=dialect_.name=="prql"&&is("FROM")?pipeline():
            (is("SELECT")||is("WITH"))?query():expression();
        take(";");if(pos_!=tokens_.size()) fail("Unexpected token");
        return root;
    }
};
Tree parse_tokens(std::string_view sql,const Dialect& d,std::vector<Token> tokens) {
    auto arena=std::make_shared<Arena>(d.name);
    Parser p(sql,d,*arena,std::move(tokens));
    arena->root=p.parse_one();
#ifdef C13_COMPACT_AST
    // Keep small trees in their original layout to avoid a second allocation
    // and breadth-first traversal on the parse path.
    constexpr size_t min_packed_nodes=64;
    if(arena->nodes.size()>=min_packed_nodes)return compact({arena,arena->root});
#endif
    return {arena,arena->root};
}
}

Tree parse(std::string_view sql,std::string_view dialect) {
    auto d=Dialect::get(dialect);
    return parse_tokens(sql,d,scan(sql,d));
}

std::vector<Tree> parse_statements(std::string_view sql,std::string_view dialect) {
    auto d=Dialect::get(dialect);
    auto tokens=scan(sql,d);
    std::vector<Tree> result;
    auto append=[&](std::vector<Token> batch) {
        if(std::none_of(batch.begin(),batch.end(),[](Token t){return t.kind!=Kind::comment;}))
            result.push_back({nullptr,missing});
        else
            result.push_back(parse_tokens(sql,d,std::move(batch)));
    };
    if(sql.find(';')==sql.npos) {
        append(std::move(tokens));
        return result;
    }
    auto first=tokens.begin();
    for(auto it=first;it!=tokens.end();++it) {
        if(it->kind==Kind::punctuation && sql[it->start]==';') {
            append(std::vector<Token>(first,it));
            first=std::next(it);
        }
    }
    if(first!=tokens.end() || result.empty())append(std::vector<Token>(first,tokens.end()));
    return result;
}
}
